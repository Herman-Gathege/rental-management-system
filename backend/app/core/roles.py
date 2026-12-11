# backend/app/core/roles.py
LANDLORD = "LANDLORD"
PROPERTY_MANAGER = "PROPERTY_MANAGER"
FINANCE = "FINANCE"
TENANT = "TENANT"
SYSTEM = "SYSTEM"

ALL_ROLES = [
    LANDLORD,
    PROPERTY_MANAGER,
    FINANCE,
    TENANT,
    SYSTEM,
]

# Roles allowed to edit payments/charges (money-handling roles)
MONEY_ROLES = {LANDLORD, FINANCE}
