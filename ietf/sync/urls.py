
from ietf.sync import views
from ietf.utils.urls import url

urlpatterns = [
    url(r'^(?P<org>\w+)/notify/(?P<notification>\w+)/$', views.notify),
]

