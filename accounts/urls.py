from django.urls import path

from .views import (
    CreateUserView,
    LoginView,
    LogoutView,
    ManageProductsTestView,
    ProductsTestView,
    ProtectedView,
    UsersListView,
    UpdateUserView,
)

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("protected/", ProtectedView.as_view(), name="protected"),
    path("products-test/", ProductsTestView.as_view(), name="products-test"),
    path(
        "manage-products-test/",
        ManageProductsTestView.as_view(),
        name="manage-products-test",
    ),
    path("users/", UsersListView.as_view(), name="users-list"),
    path("users/create/", CreateUserView.as_view(), name="create-user"),
    path("users/<int:user_id>/", UpdateUserView.as_view(), name="update-user"),
]
