from django.contrib import admin
from .models import Nasabah, KartuATM, Rekening, Antrean, FormTransaksi


@admin.register(Nasabah)
class NasabahAdmin(admin.ModelAdmin):
    list_display = ['id', 'username', 'nama_lengkap', 'created_at']
    search_fields = ['username', 'nama_lengkap']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(KartuATM)
class KartuATMAdmin(admin.ModelAdmin):
    list_display = ['id', 'nomor_kartu_masked', 'user', 'created_at']
    search_fields = ['nomor_kartu', 'user__username']
    readonly_fields = ['id', 'created_at', 'updated_at']
    
    def nomor_kartu_masked(self, obj):
        return f"****{obj.nomor_kartu[-4:]}"
    nomor_kartu_masked.short_description = 'Nomor Kartu'


@admin.register(Rekening)
class RekeningAdmin(admin.ModelAdmin):
    list_display = ['id', 'nomor_rekening', 'user', 'saldo', 'created_at']
    search_fields = ['nomor_rekening', 'user__username']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(Antrean)
class AntreanAdmin(admin.ModelAdmin):
    list_display = ['id', 'nomor_antrean', 'status', 'prioritas', 'user', 'created_at']
    list_filter = ['status', 'prioritas']
    search_fields = ['nomor_antrean', 'user__username']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(FormTransaksi)
class FormTransaksiAdmin(admin.ModelAdmin):
    list_display = ['id', 'antrean', 'jenis_transaksi', 'nominal', 'created_at']
    list_filter = ['jenis_transaksi']
    readonly_fields = ['id', 'created_at', 'updated_at']
