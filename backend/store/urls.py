from django.urls import path

from . import views

urlpatterns = [
    path('', views.home),
    path('p/<slug:slug>/', views.product),
    path('help/', views.help_page),
    path('cart/', views.cart),
    path('cart/change/', views.cart_change),
    path('quote/', views.quote),
    path('buy/', views.buy),
    path('order/<str:token>/', views.order_status),
    path('ctp/<str:token>/<str:key>/', views.ctp_status),
    path('sitemap.xml', views.sitemap),
    path('robots.txt', views.robots),
]
