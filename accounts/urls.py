from django.urls import path
from .views import LoginView, ProtectedView, ProductsTestView
from .views import LoginView, ProtectedView, ProductsTestView, ManageProductsTestView


from .views import (
    LoginView,
    ProtectedView,
    ProductsTestView,
    ManageProductsTestView,
    UsersListView,
    CreateUserView
)

urlpatterns = [
    path('login/', LoginView.as_view(), name='login'),
    path('protected/', ProtectedView.as_view(), name='protected'),
    path('products-test/', ProductsTestView.as_view(), name='products-test'),
    path('manage-products-test/', ManageProductsTestView.as_view(), name='manage-products-test'),
    path('users/', UsersListView.as_view(), name='users-list'),
    path('users/create/', CreateUserView.as_view(), name='create-user'),
]