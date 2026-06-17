"""
Tellerra Role-Based Access Control Middleware

Protects routing paths based on user roles and authentication status.
"""
from django.shortcuts import redirect
from django.contrib.auth import logout
from django.urls import resolve


class TellerraRoleMiddleware:
    """
    Middleware to enforce role-based access control for Tellerra banking system.
    
    Protection rules:
    - /staff/teller/* : Requires 'Teller' group membership
    - /staff/cs/* : Requires 'Customer Service' group membership
    - /staff/supervisor/* : Requires 'Supervisor' group or is_superuser
    - /portal/* : Requires nasabah_id in session (customer authentication)
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        # Check if path requires protection
        path = request.path
        
        # ABSOLUTE SECURITY: Redirect authenticated users away from /login/
        if path == '/login/' or path.startswith('/login'):
            # Staff user already authenticated -> redirect to workstation
            if request.user.is_authenticated:
                if request.user.is_superuser or request.user.groups.filter(name='Supervisor').exists():
                    return redirect('/staff/supervisor/')
                elif request.user.groups.filter(name='Teller').exists():
                    return redirect('/staff/teller/')
                elif request.user.groups.filter(name='Customer Service').exists():
                    return redirect('/staff/cs/')
            # Customer already authenticated -> redirect to portal
            if request.session.get('nasabah_id'):
                return redirect('/portal/')
        
        # Skip middleware for public paths
        if self._is_public_path(path):
            return self.get_response(request)
        
        # Protect staff teller paths
        if path.startswith('/staff/teller/'):
            if not self._is_authenticated_staff(request, 'Teller'):
                return redirect('login')
        
        # Protect staff CS paths
        elif path.startswith('/staff/cs/'):
            if not self._is_authenticated_staff(request, 'Customer Service'):
                return redirect('login')
        
        # Protect supervisor paths
        elif path.startswith('/staff/supervisor/'):
            if not self._is_supervisor(request):
                return redirect('login')
        
        # Protect customer portal paths
        elif path.startswith('/portal/'):
            if not self._is_authenticated_nasabah(request):
                return redirect('login')
        
        return self.get_response(request)
    
    def _is_public_path(self, path):
        """Check if path is public (no authentication required)."""
        public_paths = [
            '/',
            '/login/',
            '/logout/',
            '/queue-status/',
            '/admin/',
            '/static/',
            '/media/',
        ]
        return any(path.startswith(p) for p in public_paths) or path == '/'
    
    def _is_authenticated_staff(self, request, group_name):
        """Check if user is authenticated and belongs to specific group."""
        if not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name=group_name).exists() or request.user.is_superuser
    
    def _is_supervisor(self, request):
        """Check if user is supervisor or superuser."""
        if not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name='Supervisor').exists() or request.user.is_superuser
    
    def _is_authenticated_nasabah(self, request):
        """Check if nasabah_id exists in session (customer is logged in)."""
        return request.session.get('nasabah_id') is not None
