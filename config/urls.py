"""
URL configuration for Tellerra project.
"""
from django.contrib import admin
from django.urls import path
from banking import views

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # Public Pages
    path('', views.landing_view, name='landing'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),
    path('queue-status/', views.queue_status_view, name='queue_status'),
    
    # Staff Dashboards (Unified)
    path('staff/dashboard/', views.staff_dashboard_view, name='staff_dashboard'),
    path('staff/supervisor/', views.supervisor_dashboard_view, name='supervisor_dashboard'),
    path('staff/antrean-live/', views.antrean_live_view, name='antrean_live'),
    path('staff/riwayat-pelayanan/', views.riwayat_pelayanan_view, name='riwayat_pelayanan'),
    path('staff/profile/', views.profil_staf_view, name='profil_staf'),
    
    # HTMX Partials
    path('api/service-options/', views.service_options_partial, name='service_options'),
    
    # Customer Portal
    path('portal/', views.customer_portal_view, name='customer_portal'),
    path('portal/details/', views.customer_details_view, name='customer_details'),
    path('portal/toggle-balance/', views.toggle_balance_view, name='toggle_balance'),
    path('portal/ambil-antrean/', views.ambil_antrean_view, name='ambil_antrean'),
    path('portal/transfer/', views.transfer_view, name='transfer'),
    path('portal/topup/', views.topup_view, name='topup'),
    path('portal/tagihan/', views.tagihan_view, name='tagihan'),
    path('portal/mutasi/', views.mutasi_view, name='mutasi'),
    path('portal/ticket/<int:ticket_id>/', views.ticket_detail_view, name='ticket_detail'),
    path('portal/check-in/<int:ticket_id>/', views.check_in_view, name='check_in'),
    path('portal/ticket/<int:ticket_id>/cancel/', views.cancel_ticket_view, name='cancel_ticket'),
    
    # TV Monitor Endpoints
    path('cabang/monitor/', views.monitor_tv_view, name='monitor_tv'),
    path('api/monitor/active-ticket/', views.monitor_active_api, name='monitor_active_api'),
    
    # HTMX API Endpoints
    path('api/teller-queue/', views.teller_queue_partial, name='teller_queue'),
    path('api/select-ticket/<int:ticket_id>/', views.select_ticket_view, name='select_ticket'),
    path('api/call-next/<str:queue_type>/', views.call_next_view, name='call_next'),
    path('api/recall-ticket/<int:ticket_id>/', views.recall_ticket_view, name='recall_ticket'),
    path('api/skip-ticket/<int:ticket_id>/', views.skip_ticket_view, name='skip_ticket'),
    path('api/finish-ticket/<int:ticket_id>/', views.finish_ticket_view, name='finish_ticket'),
]
