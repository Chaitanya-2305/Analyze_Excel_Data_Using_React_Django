from django.urls import path
from .views import (
    signup_view,
    login_view,
    logout_view,
    theme_data,
    export_responses_csv,
    UploadDataView,
    UploadedDataListView,
    UploadThemeCSV,
)

urlpatterns = [
    path('api/signup/', signup_view),
    path('api/login/', login_view),
    path('api/logout/', logout_view),
    path('api/themes/', theme_data),
    path('api/analyze-theme/', UploadThemeCSV.as_view()),
    path('api/csv_upload/', UploadDataView.as_view()),
    path('api/graph-data/', UploadedDataListView.as_view()),
    path('api/export-responses/', export_responses_csv),
    path('api/uploaded-files/', UploadedDataListView.as_view(), name='uploaded-files-list'),

]
