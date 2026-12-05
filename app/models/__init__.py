# Model registry.
# Alembic imports this package to discover tables: every model that should
# exist in the database must be imported here, or autogenerate won't see it.
from app.models.Settings.master_codes import MasterCode
from app.models.Settings.financial_year_model import FinancialYear
from app.models.Users.tenant_model import Tenant
from app.models.Users.role_model import Role
from app.models.Users.auth_users_model import AuthUser
from app.models.Users.permission_model import Permission
from app.models.Users.role_permission_model import RolePermission
from app.models.Tenders.tender_model import Tender
from app.models.Tenders.tender_item_model import TenderItem
from app.models.Vendors.vendor_model import Vendor
from app.models.Vendors.vendor_user_model import VendorUser

__all__ = ["MasterCode", "FinancialYear","Tenant", "Role", "AuthUser", "Permission", "RolePermission", "Tender", "TenderItem", "Vendor", "VendorUser"]
