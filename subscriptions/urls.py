from django.urls import path

from .views import subscription_status


urlpatterns = [

    path(
        "status/",
        subscription_status,
        name="subscription_status"
    ),

]