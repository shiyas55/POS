from django.urls import path

from .views import (
    AuditLogView,
    BackupListCreateView,
    BackupRestoreView,
    BootstrapStatusView,
    BusinessModesView,
    BusinessProfileView,
    DatabaseConfigureView,
    DatabaseStatusView,
    DatabaseTestView,
    FeatureMatrixView,
    InitialSetupView,
    LoginView,
    LogoutView,
    RfidNfcLoginView,
    UserDetailView,
    UserListCreateView,
)

urlpatterns = [
    path("bootstrap/", BootstrapStatusView.as_view(), name="bootstrap-status"),
    path("setup/", InitialSetupView.as_view(), name="initial-setup"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/rfid-login/", RfidNfcLoginView.as_view(), name="auth-rfid-login"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("profile/", BusinessProfileView.as_view(), name="business-profile"),
    path("features/", FeatureMatrixView.as_view(), name="feature-matrix"),
    path("modes/", BusinessModesView.as_view(), name="business-modes"),
    path("users/", UserListCreateView.as_view(), name="user-list-create"),
    path("users/<uuid:pk>/", UserDetailView.as_view(), name="user-detail"),
    path("backup/", BackupListCreateView.as_view(), name="backup-list-create"),
    path("backup/restore/", BackupRestoreView.as_view(), name="backup-restore"),
    path("database/", DatabaseStatusView.as_view(), name="database-status"),
    path("database/test/", DatabaseTestView.as_view(), name="database-test"),
    path("database/configure/", DatabaseConfigureView.as_view(), name="database-configure"),
    path("audit/", AuditLogView.as_view(), name="audit-logs"),
]
