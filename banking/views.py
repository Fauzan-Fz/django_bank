"""
Tellerra Banking Views

Handles all views for the omnichannel queue management system including:
- Public landing page
- Authentication with role-based redirection
- Staff dashboards (Teller, CS, Supervisor)
- Customer portal
- HTMX-powered queue operations
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import Group
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, HttpResponseForbidden
from django.utils import timezone
from django.db.models import Count, Avg, Q, F
from django.views.decorators.http import require_POST
from django.db import transaction
from datetime import datetime
import json

from .models import Nasabah, KartuATM, Rekening, Antrean, FormTransaksi, Cabang


# ============================================================================
# PUBLIC VIEWS
# ============================================================================

def landing_view(request):
    """
    Public landing page for Tellerra.
    Premium fintech marketing page.
    """
    return render(request, 'banking/landing.html')


def login_view(request):
    """
    Unified authentication handling both Django Staff Users and Nasabah customers.
    
    Logic:
    1. First check if username exists in Django's User model (staff)
       - Authenticate via standard auth.login
       - Redirect based on Group: Teller → /staff/teller/, CS → /staff/cs/, Supervisor → /staff/supervisor/
    
    2. If not a staff user, check banking_nasabah table (customer)
       - Verify username and access code match
       - Store nasabah_id in session
       - Redirect to Customer Portal /portal/
    
    HTMX Fix: Returns HX-Redirect header for HTMX requests to ensure proper URL update.
    """
    # ABSOLUTE SECURITY: Check for active session at entry point
    is_htmx = request.headers.get('HX-Request') == 'true'
    
    # Staff user already authenticated -> instant redirect
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.groups.filter(name='Supervisor').exists():
            redirect_url = '/staff/supervisor/'
        elif request.user.groups.filter(name__in=['Teller', 'Customer Service']).exists():
            # Unified dashboard for all operational staff
            redirect_url = '/staff/dashboard/'
        else:
            redirect_url = '/portal/'
        
        if is_htmx:
            response = HttpResponse('')
            response['HX-Redirect'] = redirect_url
            return response
        return redirect(redirect_url)
    
    # Customer already authenticated -> instant redirect
    if request.session.get('nasabah_id'):
        if is_htmx:
            response = HttpResponse('')
            response['HX-Redirect'] = '/portal/'
            return response
        return redirect('customer_portal')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # STEP 1: Check if this is a Django Staff User
        try:
            from django.contrib.auth.models import User
            user = User.objects.get(username=username)
            
            # Authenticate as staff
            auth_user = authenticate(request, username=username, password=password)
            if auth_user is not None:
                login(request, auth_user)
                
                # Determine redirect URL based on role
                if auth_user.is_superuser or auth_user.groups.filter(name='Supervisor').exists():
                    redirect_url = '/staff/supervisor/'
                elif auth_user.groups.filter(name__in=['Teller', 'Customer Service']).exists():
                    # Unified dashboard for all operational staff (Teller & CS)
                    redirect_url = '/staff/dashboard/'
                else:
                    redirect_url = '/portal/'
                
                # HTMX Fix: Return HX-Redirect header for proper client-side redirect
                if is_htmx:
                    response = HttpResponse('')
                    response['HX-Redirect'] = redirect_url
                    return response
                return redirect(redirect_url)
            else:
                return render(request, 'banking/login.html', {
                    'error': 'Invalid password for staff account'
                })
                
        except User.DoesNotExist:
            # STEP 2: Not a staff user - check Nasabah (customer) table
            pass
        
        # Check Nasabah credentials
        try:
            nasabah = Nasabah.objects.get(username=username)
            
            # Verify access code/password
            if nasabah.kode_akses == password:
                # Store nasabah_id in session for customer authentication
                request.session['nasabah_id'] = nasabah.id
                request.session['nasabah_username'] = nasabah.username
                request.session['nasabah_nama'] = nasabah.nama_lengkap
                
                # HTMX Fix: Return HX-Redirect header for proper client-side redirect
                if is_htmx:
                    response = HttpResponse('')
                    response['HX-Redirect'] = '/portal/'
                    return response
                return redirect('customer_portal')
            else:
                return render(request, 'banking/login.html', {
                    'error': 'Invalid access code for customer account'
                })
                
        except Nasabah.DoesNotExist:
            return render(request, 'banking/login.html', {
                'error': 'Username not found'
            })
    
    return render(request, 'banking/login.html')


def logout_view(request):
    """Logout and redirect to landing page."""
    # Clear nasabah session if exists
    if 'nasabah_id' in request.session:
        del request.session['nasabah_id']
    if 'nasabah_username' in request.session:
        del request.session['nasabah_username']
    if 'nasabah_nama' in request.session:
        del request.session['nasabah_nama']
    
    logout(request)
    return redirect('landing')


# ============================================================================
# CUSTOMER PORTAL
# ============================================================================

def customer_portal_view(request):
    """
    Customer portal dashboard.
    Shows queue tickets, account info, and quick actions.
    Protected by middleware - requires nasabah_id in session.
    """
    # Get nasabah from session (set by middleware or login)
    nasabah_id = request.session.get('nasabah_id')
    
    if not nasabah_id:
        return redirect('login')
    
    try:
        nasabah = Nasabah.objects.get(id=nasabah_id)
    except Nasabah.DoesNotExist:
        # Invalid nasabah_id in session, clear and redirect
        if 'nasabah_id' in request.session:
            del request.session['nasabah_id']
        return redirect('login')
    
    # Get active queue tickets for this customer
    active_queues = Antrean.objects.filter(
        user=nasabah,
        status__in=['RESERVED', 'WAITING', 'PROCESSING']
    ).select_related('user').prefetch_related('form_transaksi')
    
    # Get customer's accounts
    rekening_list = Rekening.objects.filter(user=nasabah)
    
    # Dynamic tier engine based on total balance
    total_saldo = sum(r.saldo for r in rekening_list)
    if total_saldo >= 40_000_000:
        tier = 'Platinum'
        tier_color = 'text-slate-100 bg-slate-700'
    elif total_saldo >= 10_000_000:
        tier = 'Gold'
        tier_color = 'text-amber-800 bg-amber-100'
    else:
        tier = 'Silver'
        tier_color = 'text-slate-600 bg-slate-100'
    
    # Get all branches for booking form
    all_branches = Cabang.objects.all().order_by('nama_cabang')
    
    context = {
        'nasabah': nasabah,
        'active_queues': active_queues,
        'rekening_list': rekening_list,
        'user': nasabah,
        'tier': tier,
        'tier_color': tier_color,
        'total_saldo': total_saldo,
        'all_branches': all_branches,
    }
    return render(request, 'banking/customer_portal.html', context)


def customer_details_view(request):
    """
    Customer details page — full account, card status, and profile.
    Protected by nasabah_id session.
    """
    nasabah_id = request.session.get('nasabah_id')
    if not nasabah_id:
        return redirect('login')
    
    try:
        nasabah = Nasabah.objects.get(id=nasabah_id)
    except Nasabah.DoesNotExist:
        return redirect('login')
    
    rekening_list = Rekening.objects.filter(user=nasabah)
    kartu_list = KartuATM.objects.filter(user=nasabah)
    
    total_saldo = sum(r.saldo for r in rekening_list)
    if total_saldo >= 40_000_000:
        tier = 'Platinum'
        tier_color = 'text-slate-100 bg-slate-700'
    elif total_saldo >= 10_000_000:
        tier = 'Gold'
        tier_color = 'text-amber-800 bg-amber-100'
    else:
        tier = 'Silver'
        tier_color = 'text-slate-600 bg-slate-100'
    
    context = {
        'nasabah': nasabah,
        'rekening_list': rekening_list,
        'kartu_list': kartu_list,
        'tier': tier,
        'tier_color': tier_color,
        'total_saldo': total_saldo,
    }
    return render(request, 'banking/customer_details.html', context)


# Service options for dynamic HTMX loading
TELLER_SERVICE_OPTIONS = [
    ('Setor Tunai Saldo', 'Setor Tunai Saldo'),
    ('Tarik Tunai Mandiri', 'Tarik Tunai Mandiri'),
    ('Transfer Luring (LLG/RTGS)', 'Transfer Luring (LLG/RTGS)'),
    ('Kliring Cek Bank', 'Kliring Cek Bank'),
    ('Penukaran Uang Pecahan', 'Penukaran Uang Pecahan'),
]

CS_SERVICE_OPTIONS = [
    ('Keluhan Aplikasi E-Banking', 'Keluhan Aplikasi E-Banking'),
    ('Pembukaan Rekening Baru', 'Pembukaan Rekening Baru'),
    ('Masalah Kartu ATM / PIN', 'Masalah Kartu ATM / PIN'),
    ('Pengkinian Data (KYC Update)', 'Pengkinian Data (KYC Update)'),
    ('Blokir / Ganti Kartu Hilang', 'Blokir / Ganti Kartu Hilang'),
]


def service_options_partial(request):
    """
    HTMX endpoint: Returns service options for Teller vs CS tabs.
    Uses session validation (not @login_required) for HTMX compatibility.
    """
    # Session-based validation for customer portal
    if not request.session.get('nasabah_id'):
        return HttpResponse('')
    
    counter_type = request.GET.get('counter_type', 'TELLER')
    
    if counter_type == 'TELLER':
        options = TELLER_SERVICE_OPTIONS
    else:
        options = CS_SERVICE_OPTIONS
    
    html = '<option value="" disabled selected>Pilih jenis layanan</option>'
    for value, label in options:
        html += f'<option value="{value}">{label}</option>'
    
    return HttpResponse(html)


def ambil_antrean_view(request):
    """
    Displays the online booking form (GET) and handles its submission (POST).
    Generates a ticket with 'TP' (Teller Priority) or 'CP' (CS Priority) prefix.
    
    Queue Prefix Logic:
    - TPxxx: Online Priority Teller (prefix 'TP')
    - CPxxx: Online Priority Customer Service (prefix 'CP')
    """
    if not request.session.get('nasabah_id'):
        if request.headers.get('HX-Request') == 'true':
            response = HttpResponse('')
            response['HX-Redirect'] = '/login/'
            return response
        return redirect('login')
        
    nasabah_id = request.session.get('nasabah_id')
    nasabah = get_object_or_404(Nasabah, id=nasabah_id)
    
    # Validation: 1 Active Ticket per customer
    active_ticket = Antrean.objects.filter(
        user=nasabah, 
        status__in=['RESERVED', 'WAITING']
    ).exists()
    
    if active_ticket:
        response = redirect('customer_portal')
        response['HX-Redirect'] = '/portal/'
        response['HX-Trigger'] = '{"showToast": {"message": "Anda masih memiliki tiket antrean yang aktif! Selesaikan atau batalkan tiket saat ini terlebih dahulu.", "type": "error"}}'
        messages.error(request, "Anda masih memiliki tiket antrean yang aktif! Selesaikan atau batalkan tiket saat ini terlebih dahulu.")
        return response

    all_branches = Cabang.objects.all().order_by('nama_cabang')

    if request.method == 'POST':
        cabang_id = request.POST.get('cabang')
        tipe_layanan = request.POST.get('tipe_layanan')
        nomor_hp = request.POST.get('nomor_hp')
        counter_type = request.POST.get('counter_type', 'TELLER')  # TELLER or CS
        
        cabang = get_object_or_404(Cabang, id=cabang_id)
        
        # Determine prefix based on counter type
        # TP = Teller Priority (Online), CP = CS Priority (Online)
        prefix = 'TP' if counter_type == 'TELLER' else 'CP'
        
        today = timezone.now().date()
        count = Antrean.objects.filter(
            cabang=cabang,
            nomor_antrean__startswith=prefix,
            created_at__date=today
        ).count()
        
        token_num = f"{prefix}{count + 1:03d}"
        
        antrean = Antrean.objects.create(
            nomor_antrean=token_num,
            status='RESERVED',
            prioritas=1,  # Online Priority
            user=nasabah,
            cabang=cabang,
            tipe_layanan=tipe_layanan,
            nomor_hp=nomor_hp
        )
        
        # HTMX Redirect: Return HX-Redirect header for smooth navigation
        response = HttpResponse()
        response['HX-Redirect'] = reverse('ticket_detail', args=[antrean.id])
        return response

    context = {
        'nasabah': nasabah,
        'all_branches': all_branches,
        'teller_options': TELLER_SERVICE_OPTIONS,
        'cs_options': CS_SERVICE_OPTIONS,
    }
    return render(request, 'banking/ambil_antrean.html', context)


def transfer_view(request):
    """
    Handles internal bank transfers between Tellerra accounts.
    Requires ATM PIN verification via modal.
    """
    if not request.session.get('nasabah_id'):
        return redirect('login')
        
    nasabah_id = request.session.get('nasabah_id')
    nasabah = get_object_or_404(Nasabah, id=nasabah_id)
    rekening_asal = Rekening.objects.filter(user=nasabah).first()
    
    if request.method == 'POST':
        target_account_num = request.POST.get('target_account')
        amount = request.POST.get('amount')
        notes = request.POST.get('notes', '')
        pin = request.POST.get('pin')
        
        try:
            amount = float(amount)
            if amount <= 0:
                raise ValueError("Nominal harus lebih dari 0")
        except ValueError as e:
            messages.error(request, str(e))
            return redirect('transfer')

        # 1. PIN Verification
        kartu = KartuATM.objects.filter(user=nasabah).first()
        if not kartu or kartu.pin_atm != pin:
            messages.error(request, "PIN ATM yang Anda masukkan salah!")
            return redirect('transfer')

        # 2. Target Account & Balance Check
        rekening_tujuan = Rekening.objects.filter(nomor_rekening=target_account_num).first()
        if not rekening_tujuan:
            messages.error(request, "Nomor rekening tujuan tidak ditemukan!")
            return redirect('transfer')
            
        if rekening_tujuan == rekening_asal:
            messages.error(request, "Tidak dapat mentransfer ke rekening sendiri!")
            return redirect('transfer')

        if rekening_asal.saldo < amount:
            messages.error(request, "Saldo Anda tidak mencukupi untuk melakukan transfer ini.")
            return redirect('transfer')

        # 3. Execute Transfer in Transaction
        try:
            with transaction.atomic():
                # Deduct from sender
                rekening_asal.saldo = F('saldo') - amount
                rekening_asal.save()
                
                # Add to receiver
                rekening_tujuan.saldo = F('saldo') + amount
                rekening_tujuan.save()
                
                # Log DEBIT mutation for sender
                FormTransaksi.objects.create(
                    rekening=rekening_asal,
                    jenis_transaksi=FormTransaksi.JENIS_DEBIT,
                    nominal=amount,
                    rekening_tujuan=target_account_num,
                    keterangan=f"Transfer ke {target_account_num} - {notes}"
                )
                
                # Log KREDIT mutation for receiver
                FormTransaksi.objects.create(
                    rekening=rekening_tujuan,
                    jenis_transaksi=FormTransaksi.JENIS_KREDIT,
                    nominal=amount,
                    keterangan=f"Transfer dari {rekening_asal.nomor_rekening} - {notes}"
                )
                
            messages.success(request, f"Transfer sebesar Rp {amount:,.2f} ke {target_account_num} Berhasil!")
            return redirect('customer_portal')
            
        except Exception as e:
            messages.error(request, f"Gagal memproses transfer: {str(e)}")
            return redirect('transfer')

    return render(request, 'banking/transfer.html', {
        'nasabah': nasabah,
        'rekening': rekening_asal
    })


def topup_view(request):
    """
    Handles E-Wallet top-up payments (GoPay, OVO, DANA, ShopeePay, LinkAja).
    Requires ATM PIN verification via modal.
    """
    if not request.session.get('nasabah_id'):
        return redirect('login')

    nasabah_id = request.session.get('nasabah_id')
    nasabah = get_object_or_404(Nasabah, id=nasabah_id)
    rekening_asal = Rekening.objects.filter(user=nasabah).first()

    if request.method == 'POST':
        provider = request.POST.get('provider')
        phone_number = request.POST.get('phone_number')
        amount = request.POST.get('amount')
        pin = request.POST.get('pin')

        try:
            amount = float(amount)
            if amount <= 0:
                raise ValueError("Nominal harus lebih dari 0")
        except ValueError as e:
            messages.error(request, str(e))
            return redirect('topup')

        # 1. PIN Verification
        kartu = KartuATM.objects.filter(user=nasabah).first()
        if not kartu or kartu.pin_atm != pin:
            messages.error(request, "PIN ATM yang Anda masukkan salah!")
            return redirect('topup')

        # 2. Balance Check
        if rekening_asal.saldo < amount:
            messages.error(request, "Saldo Anda tidak mencukupi untuk melakukan top up ini.")
            return redirect('topup')

        # 3. Execute Top Up in Transaction
        try:
            with transaction.atomic():
                # Deduct from sender
                rekening_asal.saldo = F('saldo') - amount
                rekening_asal.save()

                # Log DEBIT mutation
                FormTransaksi.objects.create(
                    rekening=rekening_asal,
                    jenis_transaksi=FormTransaksi.JENIS_DEBIT,
                    nominal=amount,
                    keterangan=f"Top Up {provider} - {phone_number}"
                )

            messages.success(request, f"Top Up {provider} sebesar Rp {amount:,.2f} ke {phone_number} Berhasil!")
            return redirect('customer_portal')

        except Exception as e:
            messages.error(request, f"Gagal memproses top up: {str(e)}")
            return redirect('topup')

    return render(request, 'banking/topup.html', {
        'nasabah': nasabah,
        'rekening': rekening_asal
    })


def tagihan_view(request):
    """
    Handles bill payments (PLN, PDAM, BPJS, Internet).
    Requires ATM PIN verification via modal.
    """
    if not request.session.get('nasabah_id'):
        return redirect('login')

    nasabah_id = request.session.get('nasabah_id')
    nasabah = get_object_or_404(Nasabah, id=nasabah_id)
    rekening_asal = Rekening.objects.filter(user=nasabah).first()

    if request.method == 'POST':
        biller = request.POST.get('biller')
        customer_id = request.POST.get('customer_id')
        amount = request.POST.get('amount')
        pin = request.POST.get('pin')

        try:
            amount = float(amount)
            if amount <= 0:
                raise ValueError("Nominal harus lebih dari 0")
        except ValueError as e:
            messages.error(request, str(e))
            return redirect('tagihan')

        # 1. PIN Verification
        kartu = KartuATM.objects.filter(user=nasabah).first()
        if not kartu or kartu.pin_atm != pin:
            messages.error(request, "PIN ATM yang Anda masukkan salah!")
            return redirect('tagihan')

        # 2. Balance Check
        if rekening_asal.saldo < amount:
            messages.error(request, "Saldo Anda tidak mencukupi untuk melakukan pembayaran ini.")
            return redirect('tagihan')

        # 3. Execute Payment in Transaction
        try:
            with transaction.atomic():
                # Deduct from sender
                rekening_asal.saldo = F('saldo') - amount
                rekening_asal.save()

                # Log DEBIT mutation
                FormTransaksi.objects.create(
                    rekening=rekening_asal,
                    jenis_transaksi=FormTransaksi.JENIS_DEBIT,
                    nominal=amount,
                    keterangan=f"Pembayaran {biller} - ID {customer_id}"
                )

            messages.success(request, f"Pembayaran {biller} sebesar Rp {amount:,.2f} Berhasil!")
            return redirect('customer_portal')

        except Exception as e:
            messages.error(request, f"Gagal memproses pembayaran: {str(e)}")
            return redirect('tagihan')

    return render(request, 'banking/tagihan.html', {
        'nasabah': nasabah,
        'rekening': rekening_asal
    })


def mutasi_view(request):
    """
    Displays account mutation history filtered by date range.
    """
    if not request.session.get('nasabah_id'):
        return redirect('login')
        
    nasabah_id = request.session.get('nasabah_id')
    nasabah = get_object_or_404(Nasabah, id=nasabah_id)
    rekening = Rekening.objects.filter(user=nasabah).first()
    
    tanggal_mulai = request.GET.get('tanggal_mulai')
    tanggal_selesai = request.GET.get('tanggal_selesai')
    
    mutasi_list = []
    if tanggal_mulai and tanggal_selesai:
        try:
            start_date = datetime.strptime(tanggal_mulai, '%Y-%m-%d').date()
            end_date = datetime.strptime(tanggal_selesai, '%Y-%m-%d').date()
            
            mutasi_list = FormTransaksi.objects.filter(
                rekening=rekening,
                created_at__date__range=[start_date, end_date]
            ).order_by('-created_at')
        except ValueError:
            messages.error(request, "Format tanggal tidak valid.")
            
    context = {
        'nasabah': nasabah,
        'rekening': rekening,
        'mutasi_list': mutasi_list,
        'tanggal_mulai': tanggal_mulai,
        'tanggal_selesai': tanggal_selesai,
    }
    return render(request, 'banking/mutasi.html', context)



def ticket_detail_view(request, ticket_id):
    """
    Displays ticket information and check-in button.
    Implements lazy auto-cancel: RESERVED tickets auto-cancelled after 20:00 with penalty.
    """
    if not request.session.get('nasabah_id'):
        if request.headers.get('HX-Request') == 'true':
            response = HttpResponse('')
            response['HX-Redirect'] = '/login/'
            return response
        return redirect('login')
        
    nasabah_id = request.session.get('nasabah_id')
    nasabah = get_object_or_404(Nasabah, id=nasabah_id)
    antrean = get_object_or_404(Antrean, id=ticket_id)
    
    # Security: ensure customer owns the ticket
    if antrean.user_id != int(nasabah_id):
        return HttpResponse("Unauthorized", status=403)
    
    # BUSINESS HOURS AUTO-CANCEL ENGINE
    # If current time >= 20:00, auto-cancel all RESERVED tickets for this customer
    current_hour = timezone.now().hour
    if current_hour >= 20:
        today = timezone.now().date()
        reserved_tickets = Antrean.objects.filter(
            user=nasabah,
            status='RESERVED',
            created_at__date=today
        )
        
        for ticket in reserved_tickets:
            try:
                with transaction.atomic():
                    # 1. Cancel the ticket
                    ticket.status = 'CANCELLED'
                    ticket.alasan_batal = 'Auto-cancelled: Melebihi jam operasional (20:00)'
                    ticket.denda_pembatalan = 5000.00
                    ticket.save()
                    
                    # 2. Deduct penalty from rekening
                    rekening = Rekening.objects.filter(user=nasabah).first()
                    if rekening:
                        rekening.saldo = F('saldo') - 5000.00
                        rekening.save()
                        
                        # 3. Log financial mutation
                        FormTransaksi.objects.create(
                            rekening=rekening,
                            antrean=ticket,
                            jenis_transaksi=FormTransaksi.JENIS_DEBIT,
                            nominal=5000.00,
                            keterangan=f"Denda Auto-Cancel Antrean {ticket.nomor_antrean} (Melebihi jam operasional)"
                        )
            except Exception:
                pass  # Continue even if one ticket fails
        
        # Refresh the ticket status if it was auto-cancelled
        antrean.refresh_from_db()
    
    context = {
        'antrean': antrean,
        'cabang': antrean.cabang,
    }
    return render(request, 'banking/ticket_detail.html', context)


@require_POST
def cancel_ticket_view(request, ticket_id):
    """
    Handles ticket cancellation with penalty and transaction logging.
    """
    if not request.session.get('nasabah_id'):
        if request.headers.get('HX-Request') == 'true':
            response = HttpResponse('')
            response['HX-Redirect'] = '/login/'
            return response
        return redirect('login')
        
    nasabah_id = request.session.get('nasabah_id')
    antrean = get_object_or_404(Antrean, id=ticket_id)
    
    # Ownership check
    if antrean.user_id != int(nasabah_id):
        return HttpResponse("Unauthorized", status=403)
        
    if antrean.status not in ['RESERVED', 'WAITING']:
        return HttpResponse("Ticket cannot be cancelled", status=400)

    alasan_batal = request.POST.get('alasan_batal')
    PENALTY_AMOUNT = 5000.00
    
    try:
        with transaction.atomic():
            # 1. Update ticket status
            antrean.status = 'CANCELLED'
            antrean.alasan_batal = alasan_batal
            antrean.denda_pembatalan = PENALTY_AMOUNT
            antrean.save()
            
            # 2. Fetch active account and deduct penalty
            rekening = Rekening.objects.filter(user_id=nasabah_id).first()
            if not rekening:
                raise ValueError("No account found for penalty deduction")
                
            rekening.saldo = F('saldo') - PENALTY_AMOUNT
            rekening.save()
            
            # 3. Log financial mutation record for penalty
            # This ensures the penalty appears in customer's mutasi.html history
            FormTransaksi.objects.create(
                rekening=rekening,
                antrean=antrean,
                jenis_transaksi=FormTransaksi.JENIS_DEBIT,
                nominal=PENALTY_AMOUNT,
                keterangan=f"Denda Pembatalan Antrean {antrean.nomor_antrean}"
            )
            
            # 4. Success Response with HTMX Redirect and Toast
            messages.warning(request, f"Antrean {antrean.nomor_antrean} berhasil dibatalkan. Denda Rp 5.000,00 telah dipotong.")
            
            # HTMX Redirect: Use reverse() for proper URL resolution
            response = HttpResponse()
            response['HX-Redirect'] = reverse('customer_portal')
            response['HX-Trigger'] = json.dumps({
                "showToast": {
                    "message": "Antrean berhasil dibatalkan. Denda Rp 5.000,00 telah dipotong dan dicatat pada riwayat mutasi Anda.",
                    "type": "warning"
                }
            })
            return response
            
    except Exception as e:
        return HttpResponse(f"Error processing cancellation: {str(e)}", status=500)


@require_POST
def check_in_view(request, ticket_id):
    """
    HTMX endpoint to check in at the branch.
    Updates status from RESERVED to WAITING.
    """
    if not request.session.get('nasabah_id'):
        if request.headers.get('HX-Request') == 'true':
            response = HttpResponse('')
            response['HX-Redirect'] = '/login/'
            return response
        return redirect('login')
        
    antrean = get_object_or_404(Antrean, id=ticket_id)
    
    if antrean.status == 'RESERVED':
        antrean.status = 'WAITING'
        antrean.save(update_fields=['status'])
        
        # Return success message with toast trigger
        response = HttpResponse('''
            <div class="p-6 bg-emerald-50 border border-emerald-100 rounded-2xl text-center">
                <div class="w-12 h-12 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-4">
                    <svg class="w-6 h-6 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"></path>
                    </svg>
                </div>
                <h3 class="text-emerald-900 font-semibold mb-1">Check-in Berhasil!</h3>
                <p class="text-emerald-600 text-sm">Anda dimasukkan ke slot panggilan berikutnya.</p>
            </div>
            <script>
                showToast("Check-in Berhasil! Anda dimasukkan ke slot panggilan berikutnya.", "success");
            </script>
        ''')
        return response
        
    return HttpResponse("Already checked in", status=400)


def register_view(request):
    """
    BCA-inspired customer e-banking registration.
    Validates ATM card existence, creates Nasabah, links card.
    """
    if request.session.get('nasabah_id'):
        return redirect('customer_portal')
    if request.user.is_authenticated:
        return redirect('/')
    
    if request.method == 'POST':
        nomor_kartu = request.POST.get('nomor_kartu', '').strip()
        email = request.POST.get('email', '').strip()
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        
        # Validate passwords match
        if password != confirm_password:
            return render(request, 'banking/register.html', {
                'error': 'Password dan konfirmasi password tidak cocok.',
                'form_data': request.POST,
            })
        
        if len(password) < 6:
            return render(request, 'banking/register.html', {
                'error': 'Password minimal 6 karakter.',
                'form_data': request.POST,
            })
        
        # Check username uniqueness
        if Nasabah.objects.filter(username=username).exists():
            return render(request, 'banking/register.html', {
                'error': 'Username sudah digunakan. Pilih username lain.',
                'form_data': request.POST,
            })
        
        # Validate ATM card
        try:
            kartu = KartuATM.objects.get(nomor_kartu=nomor_kartu)
        except KartuATM.DoesNotExist:
            return render(request, 'banking/register.html', {
                'error': 'Nomor kartu ATM tidak valid atau tidak terdaftar!',
                'form_data': request.POST,
            })
        
        # Check if card is already linked
        if kartu.user is not None:
            return render(request, 'banking/register.html', {
                'error': 'Kartu ATM ini sudah terregistrasi dalam layanan E-Banking.',
                'form_data': request.POST,
            })
        
        # Get the Rekening linked to this card to derive nama_lengkap
        # The card's rekening gives us the customer's name
        rekening = Rekening.objects.filter(
            user__kartu_atm__nomor_kartu=nomor_kartu
        ).first()
        nama_lengkap = rekening.user.nama_lengkap if rekening else username
        
        # Create new Nasabah
        from django.db import transaction
        with transaction.atomic():
            nasabah = Nasabah.objects.create(
                nama_lengkap=nama_lengkap,
                username=username,
                kode_akses=password[:6],
                pin_transaksi='000000',
                hide_balance=False,
            )
            # Link the ATM card
            kartu.user = nasabah
            kartu.save(update_fields=['user'])
        
        messages.success(request, 'Registrasi Tellerra ID Berhasil!')
        return redirect('login')
    
    return render(request, 'banking/register.html')


def queue_status_view(request):
    """
    Public queue status page.
    Displays real-time queue information for all visitors.
    If no branch is selected, shows a branch selection screen first.
    """
    # Get all branches
    cabang_list = Cabang.objects.all().order_by('nama_cabang')
    
    # Get selected branch from query parameter
    selected_branch_id = request.GET.get('cabang')
    selected_branch = None
    
    if selected_branch_id:
        try:
            selected_branch = Cabang.objects.get(id=int(selected_branch_id))
        except (Cabang.DoesNotExist, ValueError):
            pass
    
    # If no branch is selected, render the branch selection landing screen
    if not selected_branch:
        return render(request, 'banking/queue_branch_select.html', {
            'cabang_list': cabang_list,
            'is_public': True
        })
    
    # Base queryset - filtered by branch
    base_qs = Antrean.objects.filter(cabang=selected_branch)
    
    # Get currently processing tickets
    now_serving = base_qs.filter(
        status='PROCESSING'
    ).select_related('user', 'cabang').order_by('updated_at')[:10]
    
    # Get waiting tickets
    teller_waiting = base_qs.filter(
        nomor_antrean__startswith='A',
        status__in=['WAITING', 'RESERVED']
    ).select_related('user', 'cabang').order_by('created_at')[:20]
    
    cs_waiting = base_qs.filter(
        nomor_antrean__startswith='B',
        status__in=['WAITING', 'RESERVED']
    ).select_related('user', 'cabang').order_by('created_at')[:20]
    
    context = {
        'now_serving': now_serving,
        'teller_waiting': teller_waiting,
        'cs_waiting': cs_waiting,
        'teller_count': teller_waiting.count(),
        'cs_count': cs_waiting.count(),
        'now_serving_count': now_serving.count(),
        'all_branches': cabang_list,
        'selected_branch': selected_branch,
    }
    return render(request, 'banking/queue_status.html', context)


def monitor_tv_view(request):
    """
    Public TV Monitor display for bank lobby.
    Full-screen dark mode interface with auto-refreshing ticket display.
    """
    # Get branch from query parameter (for multi-branch setup)
    branch_id = request.GET.get('cabang')
    cabang = None
    if branch_id:
        try:
            cabang = Cabang.objects.get(id=int(branch_id))
        except (Cabang.DoesNotExist, ValueError):
            pass
    
    return render(request, 'banking/monitor_tv.html', {
        'cabang': cabang
    })


def monitor_active_api(request):
    """
    HTMX API: Returns the currently processing ticket for TV display.
    Called every 3 seconds by the monitor page.
    """
    # Get today's date
    from django.utils import timezone
    today = timezone.now().date()
    
    # Get branch from query parameter
    branch_id = request.GET.get('cabang')
    base_qs = Antrean.objects.filter(created_at__date=today)
    
    if branch_id:
        try:
            base_qs = base_qs.filter(cabang_id=int(branch_id))
        except ValueError:
            pass
    
    # Get the latest processing ticket
    active_ticket = base_qs.filter(
        status='PROCESSING'
    ).select_related('petugas', 'cabang').order_by('-updated_at').first()
    
    if active_ticket:
        # Determine destination based on ticket prefix
        if active_ticket.nomor_antrean.startswith(('A', 'TP')):
            destination_name = "Teller"
        elif active_ticket.nomor_antrean.startswith(('B', 'CP')):
            destination_name = "Customer Service"
        else:
            destination_name = "Loket"
        
        context = {
            'ticket': active_ticket,
            'destination_name': destination_name,
        }
        return render(request, 'banking/partials/active_ticket.html', context)
    
    # Return empty state
    return HttpResponse(
        '<div class="flex flex-col items-center justify-center h-full text-slate-500">'
        '<svg class="w-16 h-16 mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">'
        '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path>'
        '</svg>'
        '<p class="text-xl font-medium">Menunggu Antrean</p>'
        '<p class="text-sm opacity-70 mt-2">Belum ada nomor yang dipanggil</p>'
        '</div>'
    )


# ============================================================================
# STAFF DASHBOARDS
# ============================================================================

def is_teller(user):
    """Check if user is in Teller group."""
    return user.groups.filter(name='Teller').exists() or user.is_superuser


def is_cs(user):
    """Check if user is in Customer Service group."""
    return user.groups.filter(name='Customer Service').exists() or user.is_superuser


def is_supervisor(user):
    """Check if user is in Supervisor group."""
    return user.groups.filter(name='Supervisor').exists() or user.is_superuser


def get_staff_role_prefixes(user):
    """
    Returns queue prefixes based on user role.
    Teller: ['A', 'TP'] (Walk-in Teller, Online Priority Teller)
    CS: ['B', 'CP'] (Walk-in CS, Online Priority CS)
    """
    if is_teller(user):
        return ['A', 'TP'], 'TELLER', 'Teller Terminal'
    elif is_cs(user):
        return ['B', 'CP'], 'CS', 'CS Terminal'
    return [], 'UNKNOWN', 'Unknown Terminal'


@login_required
def staff_dashboard_view(request):
    """
    Unified Staff Dashboard - Read-only monitoring grid.
    Dynamically detects role and filters queue data accordingly.
    """
    # Role-based routing for supervisor
    if is_supervisor(request.user):
        return redirect('supervisor_dashboard')
    
    staff_branch = None
    if hasattr(request.user, 'staff_profile'):
        staff_branch = request.user.staff_profile.cabang
    
    if not staff_branch:
        return HttpResponse('<div class="p-4 text-red-500">Error: Staff branch not assigned</div>')
    
    today = timezone.now().date()
    prefixes, queue_type, station_label = get_staff_role_prefixes(request.user)
    
    # Build Q object for multiple prefixes
    prefix_q = Q()
    for prefix in prefixes:
        prefix_q |= Q(nomor_antrean__startswith=prefix)
    
    # Centralized Metric Aggregation
    base_qs = Antrean.objects.filter(
        cabang=staff_branch,
        created_at__date=today
    ).filter(prefix_q)
    
    # Aggregated metrics
    total_antrean = base_qs.count()
    sedang_dilayani = base_qs.filter(status='PROCESSING').count()
    sisa_antrean = base_qs.filter(status__in=['WAITING', 'SKIP']).count()
    
    # Waiting tickets for monitoring list (include SKIP for recall visibility)
    waiting_tickets = base_qs.filter(
        status__in=['WAITING', 'SKIP']
    ).select_related('user', 'cabang').order_by('prioritas', '-status', 'created_at')
    
    # Personal agent metrics
    my_total_served = Antrean.objects.filter(
        petugas=request.user,
        status='FINISHED',
        created_at__date=today
    ).count()
    
    context = {
        'staff_branch': staff_branch,
        'station_label': station_label,
        'queue_type': queue_type,
        'prefixes': prefixes,
        # Aggregated metrics
        'total_antrean': total_antrean,
        'sedang_dilayani': sedang_dilayani,
        'sisa_antrean': sisa_antrean,
        'waiting_tickets': waiting_tickets,
        # Personal metrics
        'my_total_served': my_total_served,
        'my_avg_handling_time': "10m 20s",
        'my_satisfaction_rate': "95%",
    }
    return render(request, 'banking/staff_dashboard.html', context)


@login_required
def antrean_live_view(request):
    """
    Unified Operational Live Call Hub for Teller and CS.
    Active operational cockpit with HTMX controls.
    """
    # Role-based routing for supervisor
    if is_supervisor(request.user):
        return redirect('supervisor_dashboard')
    
    staff_branch = None
    if hasattr(request.user, 'staff_profile'):
        staff_branch = request.user.staff_profile.cabang
    
    if not staff_branch:
        return HttpResponse('<div class="p-4 text-red-500">Error: Staff branch not assigned</div>')
    
    today = timezone.now().date()
    prefixes, queue_type, station_label = get_staff_role_prefixes(request.user)
    
    # Build Q object for multiple prefixes
    prefix_q = Q()
    for prefix in prefixes:
        prefix_q |= Q(nomor_antrean__startswith=prefix)
    
    # Centralized Metric Aggregation
    base_qs = Antrean.objects.filter(
        cabang=staff_branch,
        created_at__date=today
    ).filter(prefix_q)
    
    # Aggregated metrics (same as dashboard for 100% data sync)
    total_antrean = base_qs.count()
    sedang_dilayani = base_qs.filter(status='PROCESSING').count()
    sisa_antrean = base_qs.filter(status__in=['WAITING', 'SKIP']).count()
    
    # Current active ticket for THIS agent (isolated by branch and ownership)
    active_ticket = Antrean.objects.filter(
        cabang=staff_branch,
        petugas=request.user,
        status='PROCESSING'
    ).select_related('user', 'cabang').first()
    
    # Waiting tickets for the branch (include SKIP for recall visibility)
    waiting_tickets = base_qs.filter(
        status__in=['WAITING', 'SKIP']
    ).select_related('user', 'cabang').order_by('prioritas', '-status', 'created_at')
    
    # Personal agent metrics
    my_total_served = Antrean.objects.filter(
        petugas=request.user,
        status='FINISHED',
        created_at__date=today
    ).count()
    
    context = {
        'active_ticket': active_ticket,
        'waiting_tickets': waiting_tickets,
        'staff_branch': staff_branch,
        'station_label': station_label,
        'queue_type': queue_type,
        'prefixes': prefixes,
        # Aggregated metrics (100% data sync with dashboard)
        'total_antrean': total_antrean,
        'sedang_dilayani': sedang_dilayani,
        'sisa_antrean': sisa_antrean,
        # Personal metrics
        'my_total_served': my_total_served,
        'my_avg_handling_time': "10m 20s",
        'my_satisfaction_rate': "95%",
    }
    return render(request, 'banking/antrean_live.html', context)


@login_required
def riwayat_pelayanan_view(request):
    """
    Operational Log Endpoint: Displays tickets handled by the logged-in agent.
    This is purely an operational tracking log for staff, NOT a financial mutation log.
    Queries: petugas=request.user, status__in=['FINISHED', 'SKIP'], ordered by newest first.
    """
    # Role-based routing for supervisor
    if is_supervisor(request.user):
        return redirect('supervisor_dashboard')
    
    history = Antrean.objects.filter(
        petugas=request.user,
        status__in=['FINISHED', 'SKIP']
    ).select_related('user', 'cabang').order_by('-updated_at')
    
    context = {
        'history': history,
    }
    return render(request, 'banking/riwayat_pelayanan.html', context)


@login_required
def profil_staf_view(request):
    """
    Staff Profile View: Read-only display of staff information.
    Shows user details and assigned branch information.
    """
    # Role-based routing for supervisor
    if is_supervisor(request.user):
        return redirect('supervisor_dashboard')
    
    # Get staff profile with related cabang
    staff_profile = None
    cabang = None
    if hasattr(request.user, 'staff_profile'):
        staff_profile = request.user.staff_profile
        cabang = staff_profile.cabang
    
    # Get user role from groups
    role = request.user.groups.all().first()
    role_name = role.name if role else "Staff"
    
    context = {
        'staff_profile': staff_profile,
        'cabang': cabang,
        'role_name': role_name,
    }
    return render(request, 'banking/profil_staf.html', context)


@login_required
@user_passes_test(is_supervisor)
def supervisor_dashboard_view(request):
    """
    Supervisor command center with metrics and monitoring.
    Filtered by supervisor's assigned branch.
    
    Features:
    - Live queue statistics by branch
    - Staff status monitoring
    - SLA warnings for tickets > 15 min
    - System health indicators
    """
    # Get supervisor's assigned branch (or all if not assigned)
    staff_branch = None
    if hasattr(request.user, 'staff_profile'):
        staff_branch = request.user.staff_profile.cabang
    
    # Get all branches for supervisor view
    all_branches = Cabang.objects.all().order_by('nama_cabang')
    
    # Base queryset
    base_qs = Antrean.objects.all()
    if staff_branch:
        base_qs = base_qs.filter(cabang=staff_branch)
    
    # Queue counts
    teller_queue_count = base_qs.filter(
        Q(nomor_antrean__startswith='A')
    ).exclude(status='FINISHED').count()
    
    cs_queue_count = base_qs.filter(
        Q(nomor_antrean__startswith='B') | Q(nomor_antrean__startswith='P')
    ).exclude(status='FINISHED').count()
    
    # Calculate average wait time
    waiting_tickets = base_qs.filter(
        status__in=['WAITING', 'PROCESSING']
    )
    avg_wait = 8  # Default value
    if waiting_tickets.exists():
        total_wait = sum(
            int((timezone.now() - t.created_at).total_seconds() / 60)
            for t in waiting_tickets
        )
        avg_wait = int(total_wait / waiting_tickets.count())
    
    # SLA warnings (tickets waiting > 15 minutes)
    fifteen_mins_ago = timezone.now() - timezone.timedelta(minutes=15)
    sla_warnings = base_qs.filter(
        status__in=['WAITING', 'RESERVED'],
        created_at__lt=fifteen_mins_ago
    ).select_related('user', 'cabang')
    
    context = {
        'teller_queue_count': teller_queue_count,
        'cs_queue_count': cs_queue_count,
        'avg_wait': avg_wait,
        'sla_warnings': sla_warnings,
        'staff_branch': staff_branch,
        'all_branches': all_branches,
    }
    return render(request, 'banking/supervisor_dashboard.html', context)


# ============================================================================
# HTMX API ENDPOINTS (Queue Operations)
# ============================================================================

@login_required
@user_passes_test(is_teller)
def teller_queue_partial(request):
    """HTMX endpoint: Returns updated teller queue list."""
    status_filter = request.GET.get('status', 'all')
    
    queue_tickets = Antrean.objects.filter(
        Q(nomor_antrean__startswith='A') | Q(prioritas=2)
    ).exclude(status='FINISHED').select_related('user').prefetch_related('form_transaksi')
    
    if status_filter == 'waiting':
        queue_tickets = queue_tickets.filter(status='WAITING')
    elif status_filter == 'online':
        queue_tickets = queue_tickets.filter(prioritas=1)
    
    queue_tickets = queue_tickets.order_by('prioritas', 'created_at')
    
    context = {'queue_tickets': queue_tickets}
    return render(request, 'banking/partials/teller_queue_list.html', context)


@login_required
@require_POST
def select_ticket_view(request, ticket_id):
    """HTMX endpoint: Select a specific ticket to work on (including recalling skipped tickets)."""
    ticket = get_object_or_404(Antrean, id=ticket_id)
    ticket.status = Antrean.STATUS_PROCESSING
    ticket.petugas = request.user  # STRICT: Assign to selecting staff
    ticket.save()
    
    # HX-Redirect to refresh the live queue page
    response = HttpResponse()
    response['HX-Redirect'] = reverse('antrean_live')
    return response


@login_required
@require_POST
def call_next_view(request, queue_type):
    """
    HTMX endpoint: Call next ticket in queue with role-based prefix filtering.
    Teller handles: A (walk-in) and TP (online priority)
    CS handles: B (walk-in) and CP (online priority)
    """
    staff_branch = None
    if hasattr(request.user, 'staff_profile'):
        staff_branch = request.user.staff_profile.cabang
        
    if not staff_branch:
        return HttpResponse('<div class="p-4 text-red-500">Error: Staff branch not assigned</div>')

    # Get prefixes based on role
    if queue_type == 'TELLER':
        prefixes = ['TP', 'A']  # Priority: Online first (TP), then walk-in (A)
    else:
        prefixes = ['CP', 'B']  # Priority: Online first (CP), then walk-in (B)
    
    # Find next ticket: Check priority prefixes first (online bookings)
    next_ticket = None
    for prefix in prefixes:
        next_ticket = Antrean.objects.filter(
            cabang=staff_branch,
            nomor_antrean__startswith=prefix,
            status='WAITING'
        ).order_by('prioritas', 'created_at').first()
        if next_ticket:
            break
    
    if next_ticket:
        next_ticket.status = Antrean.STATUS_PROCESSING
        next_ticket.petugas = request.user  # STRICT: Assign to calling staff
        next_ticket.save()
    
    # HX-Redirect to refresh the live queue page
    response = HttpResponse()
    response['HX-Redirect'] = reverse('antrean_live')
    return response



@login_required
@require_POST
def recall_ticket_view(request, ticket_id):
    """HTMX endpoint: Recall/reannounce ticket."""
    ticket = get_object_or_404(Antrean, id=ticket_id)
    # Logic to trigger announcement (placeholder)
    # HX-Redirect to refresh the live queue page
    response = HttpResponse()
    response['HX-Redirect'] = reverse('antrean_live')
    return response


@login_required
@require_POST
def skip_ticket_view(request, ticket_id):
    """HTMX endpoint: Skip current ticket. Strict ownership check enforced."""
    ticket = get_object_or_404(Antrean, id=ticket_id)
    
    # STRICT AUTHORIZATION: Only the assigned petugas can skip this ticket
    if ticket.petugas != request.user:
        return HttpResponseForbidden("Anda tidak berhak mengubah tiket ini.")
    
    ticket.status = Antrean.STATUS_SKIP
    ticket.petugas = None  # Release ticket back to pool for later recall
    ticket.save()
    
    # HX-Redirect to refresh the live queue page
    response = HttpResponse()
    response['HX-Redirect'] = reverse('antrean_live')
    return response


@login_required
@require_POST
def finish_ticket_view(request, ticket_id):
    """HTMX endpoint: Complete ticket service. Strict ownership check enforced."""
    ticket = get_object_or_404(Antrean, id=ticket_id)
    
    # STRICT AUTHORIZATION: Only the assigned petugas can finish this ticket
    if ticket.petugas != request.user:
        return HttpResponseForbidden("Anda tidak berhak mengubah tiket ini.")
    
    ticket.status = Antrean.STATUS_FINISHED
    ticket.save()
    
    # HX-Redirect to refresh the live queue page
    response = HttpResponse()
    response['HX-Redirect'] = reverse('antrean_live')
    return response



@require_POST
def toggle_balance_view(request):
    """
    Toggle the hide_balance setting for the authenticated customer.
    Persists preference to database for cross-session consistency.
    Returns HTMX partial with updated balance display and eye icon.
    """
    # Require customer session
    nasabah_id = request.session.get('nasabah_id')
    if not nasabah_id:
        return HttpResponse('<span class="text-red-500">Unauthorized</span>', status=403)
    
    try:
        nasabah = Nasabah.objects.get(id=nasabah_id)
    except Nasabah.DoesNotExist:
        return HttpResponse('<span class="text-red-500">Account not found</span>', status=404)
    
    # Get customer's accounts for balance display
    rekening_list = Rekening.objects.filter(user=nasabah)
    
    # Toggle the hide_balance setting
    nasabah.hide_balance = not nasabah.hide_balance
    nasabah.save(update_fields=['hide_balance'])
    
    # Render partial template for HTMX swap
    from django.template.loader import render_to_string
    html = render_to_string('banking/partials/balance_toggle.html', {
        'nasabah': nasabah,
        'rekening_list': rekening_list,
        'user': nasabah,  # For template compatibility
    }, request=request)
    
    return HttpResponse(html)

