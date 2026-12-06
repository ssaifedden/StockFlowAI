// One Swagger UI for every microservice; each service serves its own schema.
window.ui = SwaggerUIBundle({
  urls: [
    { name: "Auth", url: "/api/auth/schema/" },
    { name: "Catalog", url: "/api/catalog/schema/" },
    { name: "CRM", url: "/api/crm/schema/" },
    { name: "Inventory", url: "/api/inventory/schema/" },
    { name: "Sales", url: "/api/sales/schema/" },
    { name: "Purchases", url: "/api/purchases/schema/" },
    { name: "Reporting", url: "/api/reports/schema/" },
    { name: "Documents", url: "/api/documents/schema/" },
    { name: "Audit", url: "/api/audit/schema/" },
    { name: "AI", url: "/api/ai/schema/" },
  ],
  "urls.primaryName": "Auth",
  dom_id: "#swagger-ui",
  deepLinking: true,
  persistAuthorization: true,
  presets: [SwaggerUIBundle.presets.apis, SwaggerUIStandalonePreset],
  layout: "StandaloneLayout",
});
