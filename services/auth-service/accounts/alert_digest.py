"""Daily e-mail digest of alerts for each company's managers.

Auth Service owns the users and their e-mail addresses, so the digest lives here. The alerts
themselves stay with the services that own the data (docs/ALERTS_API.md). This module reads
them through their internal routes with the service secret and sends one e-mail per company.
It sends nothing when there is nothing new.

A digest is sent when the company has at least one alert and either:
- some alert was not in the previous digest; or
- the previous digest is older than ``ALERT_DIGEST_REMIND_HOURS`` (a daily reminder).
"""
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone
from django.utils.html import escape

from .models import AlertDigest, Company, User

logger = logging.getLogger(__name__)

SOURCES = (  # (setting holding the base URL, path)
    ("INVENTORY_SERVICE_URL", "/api/inventory/internal/alerts/"),
    ("SALES_SERVICE_URL", "/api/sales/internal/alerts/"),
    ("PURCHASES_SERVICE_URL", "/api/purchases/internal/alerts/"),
)
SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
SEVERITY_LABEL = {"HIGH": "Urgent", "MEDIUM": "À traiter", "LOW": "Pour information"}


@dataclass
class CollectedAlerts:
    alerts: list = field(default_factory=list)
    unavailable: list = field(default_factory=list)  # services that did not answer


def _get_json(url):
    request = urllib.request.Request(url, headers={"X-Service-Token": settings.SERVICE_SHARED_SECRET})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode())


def collect_alerts(company_id):
    collected = CollectedAlerts()
    for setting_name, path in SOURCES:
        base = getattr(settings, setting_name, "")
        try:
            payload = _get_json(f"{base}{path}?company_id={int(company_id)}")
            collected.alerts.extend(payload.get("alerts", []))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            logger.warning("Alert digest: %s unavailable for company %s (%s)", setting_name, company_id, exc)
            collected.unavailable.append(setting_name.replace("_SERVICE_URL", "").lower())
    collected.alerts.sort(key=lambda item: (SEVERITY_ORDER.get(item.get("severity"), 9), item.get("since") or ""))
    return collected


def _snapshot_name(base_setting, path, company_id):
    """Product or supplier name through the owner's internal snapshot; None when unavailable."""
    try:
        data = _get_json(f"{getattr(settings, base_setting, '')}{path}")
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    if int(data.get("company_id") or 0) != int(company_id):
        return None
    sku = data.get("sku")
    return f"{data.get('name')} ({sku})" if sku else data.get("name")


def describe(alert, company_id, names):
    """One French sentence per alert (the demo company and its documents are French)."""
    data = alert.get("data") or {}
    kind = alert.get("type")
    if kind in ("OUT_OF_STOCK", "LOW_STOCK"):
        key = ("product", data.get("product_id"))
        if key not in names:
            names[key] = _snapshot_name("CATALOG_SERVICE_URL", f"/api/catalog/internal/product/{int(data.get('product_id'))}/", company_id)
        product = names[key] or f"Produit #{data.get('product_id')}"
        state = "en rupture" if kind == "OUT_OF_STOCK" else "sous le minimum"
        return f"{product} {state} à {data.get('warehouse_name')} : {data.get('quantity')} (minimum {data.get('minimum_stock')})."
    if kind == "OVERDUE_INVOICE":
        return (f"Facture {data.get('invoice_number')} ({data.get('customer_name')}) échue depuis "
                f"{data.get('days_overdue')} jours : reste {data.get('outstanding')} {data.get('currency')}.")
    if kind == "SUPPLIER_INVOICE_TO_REVIEW":
        key = ("supplier", data.get("supplier_id"))
        if key not in names:
            names[key] = _snapshot_name("CRM_SERVICE_URL", f"/api/crm/internal/supplier/{int(data.get('supplier_id'))}/", company_id)
        supplier = names[key] or f"Fournisseur #{data.get('supplier_id')}"
        return (f"Facture fournisseur {data.get('invoice_number')} ({supplier}, {data.get('total')} "
                f"{data.get('currency')}) à vérifier depuis {data.get('age_days')} jours.")
    if kind in ("FAILED_SAGA", "STUCK_SAGA"):
        state = "a échoué" if kind == "FAILED_SAGA" else "est bloquée"
        error = f" Dernière erreur : {data.get('last_error')}" if data.get("last_error") else ""
        return (f"L'opération {data.get('saga_type')} sur {data.get('aggregate_type')} {data.get('aggregate_id')} "
                f"{state} après {data.get('attempts')} tentative(s).{error}")
    return f"Alerte {kind}."


def recipients_for(company):
    roles = getattr(settings, "ALERT_DIGEST_ROLES", ("ADMIN", "MANAGER"))
    return sorted(set(
        User.objects.filter(company=company, is_active=True, role_assignments__role__name__in=roles)
        .values_list("email", flat=True)
    ))


def should_send(company, alert_ids, now=None):
    if not alert_ids:
        return False
    now = now or timezone.now()
    last = AlertDigest.objects.filter(company=company).order_by("-sent_at").first()
    if last is None:
        return True
    if set(alert_ids) - set(last.alert_ids):
        return True
    return last.sent_at <= now - timedelta(hours=getattr(settings, "ALERT_DIGEST_REMIND_HOURS", 24))


def build_message(company, collected, recipients):
    names = {}
    base = getattr(settings, "APP_BASE_URL", "http://localhost:5173").rstrip("/")
    counts = {level: sum(1 for item in collected.alerts if item.get("severity") == level) for level in SEVERITY_ORDER}
    subject = f"[StockFlowAI] {company.name} : {len(collected.alerts)} alerte(s)"
    if counts["HIGH"]:
        subject += f", dont {counts['HIGH']} urgente(s)"

    text_lines = [f"Bonjour,", "", f"Voici les points à traiter pour {company.name} :", ""]
    html_items = []
    for level in SEVERITY_ORDER:
        group = [item for item in collected.alerts if item.get("severity") == level]
        if not group:
            continue
        text_lines.append(f"{SEVERITY_LABEL[level]} ({len(group)})")
        html_items.append(f"<h3>{SEVERITY_LABEL[level]} ({len(group)})</h3><ul>")
        for item in group:
            sentence = describe(item, company.pk, names)
            link = f"{base}{item.get('link') or '/'}"
            text_lines.append(f"  - {sentence} {link}")
            html_items.append(f'<li>{escape(sentence)} <a href="{escape(link)}">Ouvrir</a></li>')
        text_lines.append("")
        html_items.append("</ul>")
    if collected.unavailable:
        note = "Services injoignables pendant la préparation : " + ", ".join(collected.unavailable) + "."
        text_lines += [note, ""]
        html_items.append(f"<p><em>{escape(note)}</em></p>")
    text_lines.append("Ce message est envoyé automatiquement par StockFlowAI.")

    message = EmailMultiAlternatives(
        subject=subject,
        body="\n".join(text_lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
    )
    message.attach_alternative(
        f"<p>Bonjour,</p><p>Voici les points à traiter pour <strong>{escape(company.name)}</strong> :</p>"
        + "".join(html_items)
        + "<p style='color:#64748b'>Ce message est envoyé automatiquement par StockFlowAI.</p>",
        "text/html",
    )
    return message


def send_digest(company, *, force=False, dry_run=False, now=None):
    """Returns a short status string for the command output."""
    collected = collect_alerts(company.pk)
    alert_ids = [item["id"] for item in collected.alerts if item.get("id")]
    if not force and not should_send(company, alert_ids, now):
        return f"{company.name}: nothing new ({len(alert_ids)} alert(s))"
    recipients = recipients_for(company)
    if not recipients:
        return f"{company.name}: {len(alert_ids)} alert(s) but no active ADMIN/MANAGER to notify"
    if not alert_ids:
        return f"{company.name}: no alerts"
    message = build_message(company, collected, recipients)
    if dry_run:
        return f"{company.name}: would send '{message.subject}' to {len(recipients)} recipient(s)"
    message.send()
    AlertDigest.objects.create(
        company=company, sent_at=now or timezone.now(), alert_ids=alert_ids,
        alert_count=len(alert_ids), recipients=recipients,
    )
    return f"{company.name}: sent '{message.subject}' to {len(recipients)} recipient(s)"


def companies():
    return Company.objects.order_by("pk")
