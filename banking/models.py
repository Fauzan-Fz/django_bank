"""
Tellerra Banking Models

All models inherit from SnowflakeBaseModel for 64-bit distributed ID generation.
"""
from django.db import models
from django.contrib.auth.models import User
from core.models import SnowflakeBaseModel


class Nasabah(SnowflakeBaseModel):
    """
    E-Banking customer profile.
    Represents bank customers who use digital and queue services.
    """
    nama_lengkap = models.CharField(
        max_length=100,
        help_text="Customer full name"
    )
    username = models.CharField(
        max_length=50,
        unique=True,
        help_text="Unique login username"
    )
    kode_akses = models.CharField(
        max_length=6,
        help_text="6-digit access code for quick login"
    )
    pin_transaksi = models.CharField(
        max_length=6,
        help_text="6-digit transaction PIN for security"
    )
    hide_balance = models.BooleanField(
        default=False,
        help_text="Whether to mask/hide balance display"
    )
    email = models.EmailField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Customer email address"
    )
    nomor_telepon = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="Customer phone number"
    )

    class Meta:
        verbose_name = 'Nasabah'
        verbose_name_plural = 'Nasabah'
        db_table = 'banking_nasabah'

    def __str__(self) -> str:
        return f"{self.username} - {self.nama_lengkap}"


class KartuATM(SnowflakeBaseModel):
    """
    ATM Card linked to a customer.
    Used for physical card-based transactions and queue identification.
    """
    nomor_kartu = models.CharField(
        max_length=16,
        unique=True,
        db_index=True,
        help_text="16-digit ATM card number"
    )
    pin_atm = models.CharField(
        max_length=6,
        help_text="6-digit ATM PIN"
    )
    user = models.ForeignKey(
        Nasabah,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='kartu_atm',
        help_text="Linked customer account"
    )

    class Meta:
        verbose_name = 'Kartu ATM'
        verbose_name_plural = 'Kartu ATM'
        db_table = 'banking_kartu_atm'

    def __str__(self) -> str:
        return f"****{self.nomor_kartu[-4:]}"


class Rekening(SnowflakeBaseModel):
    """
    Bank account linked to a customer.
    Tracks account balance and ownership.
    """
    nomor_rekening = models.CharField(
        max_length=10,
        unique=True,
        db_index=True,
        help_text="10-digit account number"
    )
    user = models.ForeignKey(
        Nasabah,
        on_delete=models.CASCADE,
        related_name='rekening',
        help_text="Account owner"
    )
    saldo = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=0.00,
        help_text="Account balance in IDR"
    )

    class Meta:
        verbose_name = 'Rekening'
        verbose_name_plural = 'Rekening'
        db_table = 'banking_rekening'

    def __str__(self) -> str:
        return f"{self.nomor_rekening} - {self.user.username}"


class Cabang(SnowflakeBaseModel):
    """
    Bank branch location.
    Represents physical branch offices where customers receive service.
    """
    nama_cabang = models.CharField(
        max_length=100,
        help_text="Branch name"
    )
    alamat = models.CharField(
        max_length=250,
        help_text="Branch address"
    )
    is_buka = models.BooleanField(
        default=True,
        help_text="Branch operational status"
    )

    class Meta:
        verbose_name = 'Cabang'
        verbose_name_plural = 'Cabang'
        db_table = 'banking_cabang'

    def __str__(self) -> str:
        return self.nama_cabang


class StaffProfile(SnowflakeBaseModel):
    """
    Staff user profile extension.
    Links Django users to specific branches for queue management.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='staff_profile',
        help_text="Linked Django user account"
    )
    cabang = models.ForeignKey(
        Cabang,
        on_delete=models.CASCADE,
        related_name='staff',
        help_text="Assigned branch location"
    )

    class Meta:
        verbose_name = 'Staff Profile'
        verbose_name_plural = 'Staff Profiles'
        db_table = 'banking_staffprofile'

    def __str__(self) -> str:
        return f"{self.user.username} - {self.cabang.nama_cabang}"


class Antrean(SnowflakeBaseModel):
    """
    Queue ticket for bank service.
    Manages customer queue status and priority.
    """
    # Status choices
    STATUS_RESERVED = 'RESERVED'
    STATUS_WAITING = 'WAITING'
    STATUS_PROCESSING = 'PROCESSING'
    STATUS_SKIP = 'SKIP'
    STATUS_FINISHED = 'FINISHED'
    STATUS_CANCELLED = 'CANCELLED'
    
    STATUS_CHOICES = [
        (STATUS_RESERVED, 'Reserved'),
        (STATUS_WAITING, 'Waiting'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_SKIP, 'Skipped'),
        (STATUS_FINISHED, 'Finished'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]
    
    # Priority choices
    PRIORITAS_ONLINE = 1
    PRIORITAS_OFFLINE = 2
    
    PRIORITAS_CHOICES = [
        (PRIORITAS_ONLINE, 'Online App/Web'),
        (PRIORITAS_OFFLINE, 'Offline Kiosk'),
    ]
    
    nomor_antrean = models.CharField(
        max_length=10,
        help_text="Queue ticket number (e.g., A001, P002)"
    )
    tipe_layanan = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Type of service requested (e.g., Keluhan Aplikasi E-Banking)"
    )
    nomor_hp = models.CharField(
        max_length=20,
        null=True,
        blank=True,
        help_text="Contact phone number for this ticket"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_RESERVED,
        help_text="Current queue status"
    )
    prioritas = models.IntegerField(
        choices=PRIORITAS_CHOICES,
        help_text="Queue priority: 1=Online, 2=Offline"
    )
    user = models.ForeignKey(
        Nasabah,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='antrean',
        help_text="Customer who reserved this queue"
    )
    cabang = models.ForeignKey(
        Cabang,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='antrean',
        help_text="Branch where queue was created"
    )
    petugas = models.ForeignKey(
        'auth.User', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='antrean_dilayani',
        help_text="Staff member who handled/is handling this ticket"
    )
    alasan_batal = models.TextField(
        null=True,
        blank=True,
        help_text="Reason for cancellation"
    )
    denda_pembatalan = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0.00,
        help_text="Cancellation penalty fee applied"
    )

    class Meta:
        verbose_name = 'Antrean'
        verbose_name_plural = 'Antrean'
        db_table = 'banking_antrean'
        indexes = [
            models.Index(fields=['status', 'prioritas', 'created_at']),
            models.Index(fields=['cabang', 'status']),
        ]

    def __str__(self) -> str:
        return f"{self.nomor_antrean} - {self.get_status_display()}"


class FormTransaksi(SnowflakeBaseModel):
    """
    Pre-filled transaction form linked to a queue ticket.
    Customer fills this before reaching the teller.
    """
    # Transaction type choices
    JENIS_PENARIKAN = 'PENARIKAN'
    JENIS_SETORAN = 'SETORAN'
    JENIS_TRANSFER = 'TRANSFER'
    JENIS_DENDA = 'DENDA'
    JENIS_DEBIT = 'DEBIT'
    JENIS_KREDIT = 'KREDIT'
    
    JENIS_CHOICES = [
        (JENIS_PENARIKAN, 'Penarikan'),
        (JENIS_SETORAN, 'Setoran'),
        (JENIS_TRANSFER, 'Transfer'),
        (JENIS_DENDA, 'Denda'),
        (JENIS_DEBIT, 'Debit'),
        (JENIS_KREDIT, 'Kredit'),
    ]
    
    rekening = models.ForeignKey(
        Rekening,
        on_delete=models.CASCADE,
        related_name='mutasi',
        null=True,
        blank=True,
        help_text="Account associated with this mutation"
    )
    antrean = models.ForeignKey(
        Antrean,
        on_delete=models.CASCADE,
        related_name='form_transaksi',
        null=True,
        blank=True,
        help_text="Linked queue ticket (optional for online transfers)"
    )
    keterangan = models.TextField(
        null=True,
        blank=True,
        help_text="Transaction notes/description"
    )
    jenis_transaksi = models.CharField(
        max_length=30,
        choices=JENIS_CHOICES,
        help_text="Type of transaction requested"
    )
    nominal = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        help_text="Transaction amount in IDR"
    )
    rekening_tujuan = models.CharField(
        max_length=20,
        null=True,
        blank=True,
        help_text="Destination account (for transfers only)"
    )

    class Meta:
        verbose_name = 'Form Transaksi'
        verbose_name_plural = 'Form Transaksi'
        db_table = 'banking_form_transaksi'

    def __str__(self) -> str:
        return f"{self.get_jenis_transaksi_display()} - Rp {self.nominal:,.2f}"
