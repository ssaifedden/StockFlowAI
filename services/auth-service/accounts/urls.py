from django.urls import path

from .views import CreateUserView, IntrospectView, LoginView, LogoutView, MeView, UpdateUserView, UsersListView

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", MeView.as_view(), name="me"),
    path("users/", UsersListView.as_view(), name="users-list"),
    path("users/create/", CreateUserView.as_view(), name="create-user"),
    path("users/<int:user_id>/", UpdateUserView.as_view(), name="update-user"),
    path("internal/introspect/", IntrospectView.as_view(), name="token-introspect"),
]
