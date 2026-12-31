from django.urls import path

from .views import DashboardSummaryView, FileUploadView

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("uploads/", FileUploadView.as_view(), name="file-upload"),
]
