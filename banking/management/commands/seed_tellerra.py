"""
Tellerra Database Seeding Command

Seeds the database with:
- 6 Indonesian banking branches
- Staff accounts with branch assignments
- Sample customers and accounts
- Initial queue data
"""
import random
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from banking.models import Cabang, StaffProfile, Nasabah, Rekening, Antrean


class Command(BaseCommand):
    help = 'Seed Tellerra database with branches, staff, and sample data'

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.NOTICE('🌱 Starting Tellerra database seeding...'))
        
        # Step 1: Create 6 Indonesian Banking Branches
        self._seed_branches()
        
        # Step 2: Create Staff Accounts with Branch Assignments
        self._seed_staff()
        
        # Step 3: Create Sample Customers
        self._seed_customers()
        
        # Step 4: Create Sample Queue Data
        self._seed_queues()
        
        self.stdout.write(self.style.SUCCESS('✅ Database seeding completed successfully!'))
    
    def _seed_branches(self):
        """Seed 6 real Indonesian banking branches."""
        branches_data = [
            {
                'nama_cabang': 'Cabang Jakarta Central',
                'alamat': 'Jl. MH Thamrin No. 10, Jakarta Pusat, DKI Jakarta 10340',
                'is_buka': True,
            },
            {
                'nama_cabang': 'Cabang Surabaya Gubeng',
                'alamat': 'Jl. Raya Gubeng No. 25, Surabaya, Jawa Timur 60281',
                'is_buka': True,
            },
            {
                'nama_cabang': 'Cabang Malang Raya',
                'alamat': 'Jl. Kawi No. 8, Malang, Jawa Timur 65119',
                'is_buka': True,
            },
            {
                'nama_cabang': 'Cabang Sidoarjo Square',
                'alamat': 'Jl. Diponegoro No. 45, Sidoarjo, Jawa Timur 61212',
                'is_buka': True,
            },
            {
                'nama_cabang': 'Cabang Bandung Merdeka',
                'alamat': 'Jl. Merdeka No. 12, Bandung, Jawa Barat 40111',
                'is_buka': True,
            },
            {
                'nama_cabang': 'Cabang Medan Kota',
                'alamat': 'Jl. MH Thamrin No. 8, Medan, Sumatera Utara 20212',
                'is_buka': False,
            },
        ]

        self.stdout.write('  Creating 6 Indonesian banking branches...')
        for branch_data in branches_data:
            Cabang.objects.update_or_create(
                nama_cabang=branch_data['nama_cabang'],
                defaults={
                    'alamat': branch_data['alamat'],
                    'is_buka': branch_data['is_buka'],
                }
            )
        self.stdout.write(self.style.SUCCESS(f'    ✓ Created/updated {len(branches_data)} branches'))
    
    def _seed_staff(self):
        """Seed staff accounts and assign to branches."""
        # Ensure groups exist
        teller_group, _ = Group.objects.get_or_create(name='Teller')
        cs_group, _ = Group.objects.get_or_create(name='Customer Service')
        supervisor_group, _ = Group.objects.get_or_create(name='Supervisor')
        
        # Get all branches for assignment
        branches = list(Cabang.objects.all())
        if len(branches) < 6:
            self.stdout.write(self.style.ERROR('    ✗ Not enough branches created'))
            return
        
        staff_accounts = [
            # Jakarta Central Branch Staff
            {'username': 'teller_jkt', 'password': 'TellerPass123!', 'group': teller_group, 'branch_idx': 0, 'first_name': 'Teller Jakarta'},
            {'username': 'cs_jkt', 'password': 'CSPass123!', 'group': cs_group, 'branch_idx': 0, 'first_name': 'CS Jakarta'},
            
            # Surabaya Gubeng Branch Staff
            {'username': 'teller_sby', 'password': 'TellerPass123!', 'group': teller_group, 'branch_idx': 1, 'first_name': 'Teller Surabaya'},
            {'username': 'cs_sby', 'password': 'CSPass123!', 'group': cs_group, 'branch_idx': 1, 'first_name': 'CS Surabaya'},
            
            # Additional staff for other branches
            {'username': 'teller_03', 'password': 'TellerPass123!', 'group': teller_group, 'branch_idx': 2, 'first_name': 'Teller Malang'},
            {'username': 'cs_02', 'password': 'CSPass123!', 'group': cs_group, 'branch_idx': 3, 'first_name': 'CS Sidoarjo'},
            
            # Supervisor accounts
            {'username': 'supervisor_alpha', 'password': 'SuperPass123!', 'group': supervisor_group, 'branch_idx': 4, 'first_name': 'Supervisor Alpha'},
            {'username': 'supervisor_beta', 'password': 'SuperPass123!', 'group': supervisor_group, 'branch_idx': 0, 'first_name': 'Supervisor Beta'},
        ]
        
        self.stdout.write('  Creating staff accounts with branch assignments...')
        for staff_data in staff_accounts:
            user, created = User.objects.get_or_create(
                username=staff_data['username'],
                defaults={
                    'first_name': staff_data.get('first_name', staff_data['username'].split('_')[0].title()),
                    'is_staff': True,
                }
            )
            if created:
                user.set_password(staff_data['password'])
                user.save()
                user.groups.add(staff_data['group'])
                
                # Create StaffProfile with explicit branch assignment
                StaffProfile.objects.get_or_create(
                    user=user,
                    defaults={'cabang': branches[staff_data['branch_idx']]}
                )
                self.stdout.write(f'    ✓ Created {staff_data["username"]} ({staff_data.get("first_name")}) -> {branches[staff_data["branch_idx"]].nama_cabang}')
            else:
                # Ensure StaffProfile exists and update branch for existing users
                staff_profile, sp_created = StaffProfile.objects.get_or_create(
                    user=user,
                    defaults={'cabang': branches[staff_data['branch_idx']]}
                )
                if not sp_created:
                    staff_profile.cabang = branches[staff_data['branch_idx']]
                    staff_profile.save()
                self.stdout.write(f'    ✓ Assigned {staff_data["username"]} ({staff_data.get("first_name")}) -> {branches[staff_data["branch_idx"]].nama_cabang}')
    
    def _seed_customers(self):
        """Seed sample customers with accounts."""
        sample_customers = [
            {'username': 'john_doe', 'nama': 'John Doe', 'kode': '123456', 'saldo': 12500000},
            {'username': 'jane_smith', 'nama': 'Jane Smith', 'kode': '654321', 'saldo': 25000000},
            {'username': 'ahmad_wijaya', 'nama': 'Ahmad Wijaya', 'kode': '111222', 'saldo': 8500000},
            {'username': 'siti_aminah', 'nama': 'Siti Aminah', 'kode': '333444', 'saldo': 15000000},
        ]
        
        self.stdout.write('  Creating sample customers...')
        for cust_data in sample_customers:
            nasabah, created = Nasabah.objects.get_or_create(
                username=cust_data['username'],
                defaults={
                    'nama_lengkap': cust_data['nama'],
                    'kode_akses': cust_data['kode'],
                    'nomor_telepon': '08123456789',
                    'email': f"{cust_data['username']}@example.com",
                }
            )
            
            # Create account if doesn't exist
            if not Rekening.objects.filter(user=nasabah).exists():
                Rekening.objects.create(
                    user=nasabah,
                    nomor_rekening=f"{random.randint(1000000000, 9999999999)}",
                    saldo=cust_data['saldo']
                )
                self.stdout.write(f'    ✓ Created {cust_data["nama"]} with Rp {cust_data["saldo"]:,}')
    
    def _seed_queues(self):
        """Seed sample queue tickets."""
        branches = list(Cabang.objects.all())
        nasabah_list = list(Nasabah.objects.all())
        
        if not branches or not nasabah_list:
            self.stdout.write(self.style.WARNING('  Skipping queue seeding - no branches or customers'))
            return
        
        self.stdout.write('  Creating sample queue tickets...')
        
        # Create some waiting tickets
        for i in range(1, 6):
            Antrean.objects.get_or_create(
                nomor_antrean=f"A{i:03d}",
                defaults={
                    'status': Antrean.STATUS_WAITING,
                    'prioritas': Antrean.PRIORITAS_ONLINE,
                    'user': random.choice(nasabah_list),
                    'cabang': random.choice(branches),
                }
            )
        
        # Create some service tickets
        for i in range(1, 4):
            Antrean.objects.get_or_create(
                nomor_antrean=f"B{i:03d}",
                defaults={
                    'status': Antrean.STATUS_WAITING,
                    'prioritas': Antrean.PRIORITAS_OFFLINE,
                    'cabang': random.choice(branches),
                }
            )
        
        self.stdout.write(self.style.SUCCESS('    ✓ Created sample queue tickets'))
