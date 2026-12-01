from django.db import models
from cloudinary.models import CloudinaryField
from django.db.models import Q

class Tenant(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class TenantBaseModel(models.Model):
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="%(class)s_set"
    )

    class Meta:
        abstract = True

class Plan(TenantBaseModel):
    name = models.CharField(max_length=100)
    duration = models.IntegerField()
    price = models.FloatField()

class Branch(TenantBaseModel):
    name = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    manager_name = models.CharField(max_length=255, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    capacity = models.IntegerField(blank=True, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.tenant.name} - {self.name}"

from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):

    ROLE_CHOICES = [
        ("TENANT_ADMIN", "Tenant Admin"),
        ("BRANCH_ADMIN", "Branch Admin"),
        ("STAFF", "Staff"),
    ]
    tenant = models.ForeignKey(Tenant,on_delete=models.CASCADE,null=True,blank=True,related_name="users")
    branch = models.ForeignKey(Branch,on_delete=models.SET_NULL,null=True,blank=True,related_name="users")
    role = models.CharField(max_length=20,choices=ROLE_CHOICES,default="STAFF")

    def __str__(self):
        return self.username

class Member(TenantBaseModel):
    id = models.CharField(max_length=100, primary_key=True)
    # Remove this
    # mbid = models.CharField(
    #     max_length=100,
    #     null=True,
    #     blank=True,
    #     db_index=True
    # )
    name = models.CharField(max_length=255, null=True, blank=True)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True, null=True)
    # plan = models.CharField(max_length=100, null=True, blank=True)
    # branch = models.CharField(max_length=100, null=True, blank=True)  
    plan = models.ForeignKey(Plan,on_delete=models.PROTECT,related_name="members",null=True,blank=True)
    branch = models.ForeignKey(Branch,on_delete=models.PROTECT,related_name="members",null=True,blank=True)
    join_date = models.CharField(max_length=50, blank=True, null=True)
    status = models.CharField(max_length=50, blank=True, null=True)
    photo = CloudinaryField("image",blank=True, null=True)
    height = models.FloatField(blank=True, null=True)
    weight = models.FloatField(blank=True, null=True)
    bmi = models.FloatField(blank=True, null=True, editable=False)
    age = models.IntegerField(blank=True, null=True)
    goal = models.CharField(max_length=50,
        choices=[
        ("weight_loss", "Weight Loss"),
        ("weight_gain", "Weight Gain"),
        ("muscle_gain", "Muscle Gain"),
        ("maintenance", "Maintenance"),
        ],blank=True,null=True,)
    food_category = models.CharField(max_length=50,
            choices=[
            ("vegetarian", "Vegetarian"),
            ("non_vegetarian", "Non-Vegetarian"),
            ("vegan", "Vegan"),
            ],blank=True,null=True,)
    blood_group = models.CharField(max_length=20, blank=True, null=True)
    location = models.CharField(max_length=255, blank=True, null=True)
    adhaar_number = models.CharField(max_length=50, blank=True, null=True)
    paid_amount = models.FloatField(default=0)
    due_amount = models.FloatField(default=0)
    expiry_date = models.DateField(blank=True, null=True, editable=False)
    gender = models.CharField(max_length=20, blank=True, null=True)
    is_paused = models.BooleanField(default=False)
    pause_start_date = models.DateField(blank=True, null=True)
    used_pause_days = models.PositiveIntegerField(default=0)
    pause_expiry_date = models.DateField(blank=True,null=True)
    current_workout_day = models.PositiveIntegerField(default=1)
    workout_plan = models.JSONField(default=list, blank=True)
    workout_experience_level = models.CharField(
    max_length=20,
    choices=[
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
    ],blank=True,default="",)
    membership_start_date = models.DateField(null=True,blank=True,help_text="Start date of the current membership cycle")

from django.core.exceptions import ValidationError


class MemberPause(TenantBaseModel):
    member = models.ForeignKey(Member,on_delete=models.CASCADE,related_name="pause_history",)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    allowed_days = models.PositiveIntegerField(default=0)
    paused_days = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["member"],
                condition=models.Q(end_date__isnull=True),
                name="unique_active_pause_per_member",
            ),
        ]

    def clean(self):
        super().clean()

        if self.end_date and self.end_date <= self.start_date:
            raise ValidationError({
                "end_date": "End date must be after start date."
            })

        if self.paused_days > self.allowed_days:
            raise ValidationError({
                "paused_days": "Paused days cannot exceed allowed days."
            })

        if self.tenant_id and self.member_id:
            if self.member.tenant_id != self.tenant_id:
                raise ValidationError({
                    "tenant": "Pause and member must belong to the same tenant."
                })

    def __str__(self):
        return f"{self.member.name} - {self.start_date}"

class Staffs(TenantBaseModel):

    ROLE_CHOICES = [
        ("Trainer", "Trainer"),
        ("Receptionist", "Receptionist"),
        ("Manager", "Manager"),
        ("Accountant", "Accountant"),
        ("Cleaner", "Cleaner"),
    ]

    STATUS_CHOICES = [
        ("Active", "Active"),
        ("Inactive", "Inactive"),
    ]
    name = models.CharField(max_length=100, blank=True, null=True)
    role = models.CharField(max_length=100,blank=True,null=True)
    specialization = models.CharField(max_length=255,blank=True,null=True)
    phone = models.CharField(max_length=15,blank=True,null=True)
    experience = models.CharField(max_length=50,blank=True,null=True)
    joining_date = models.DateField(blank=True,null=True)
    salary = models.DecimalField(max_digits=10,decimal_places=2,default=0)
    status = models.CharField(max_length=10,choices=STATUS_CHOICES,default="Active")
    branch = models.ForeignKey(Branch,on_delete=models.PROTECT,related_name="staff_members",null=True,blank=True)

    def __str__(self):
        return self.name or "Staff"

    
class BiometricConnection(TenantBaseModel):

    CONNECTION_CHOICES = [
        ("SOAP", "eSSL SOAP"),
        ("TCP", "Direct TCP/IP"),
        ("ISAPI", "Hikvision ISAPI"),
    ]

    ISAPI_SCHEME_CHOICES = [
        ("http", "HTTP"),
        ("https", "HTTPS"),
    ]

    name = models.CharField(max_length=150)

    connection_type = models.CharField(
        max_length=10,
        choices=CONNECTION_CHOICES,
        default="SOAP",
    )

    # SOAP CONFIGURATION

    soap_url = models.URLField(
        max_length=500,
        blank=True,
        default="",
    )

    soap_username = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # COMMON CREDENTIALS

    encrypted_password = models.TextField(
        blank=True,
        default="",
        editable=False,
    )

    credential_key = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # TCP / ISAPI CONFIGURATION

    ip_address = models.GenericIPAddressField(
        protocol="IPv4",
        null=True,
        blank=True,
    )

    port = models.PositiveIntegerField(
        default=4370
    )

    # HIKVISION ISAPI CONFIGURATION

    isapi_username = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    isapi_scheme = models.CharField(
        max_length=5,
        choices=ISAPI_SCHEME_CHOICES,
        default="https",
    )

    # COMMON CONNECTION SETTINGS

    timeout = models.PositiveIntegerField(
        default=30
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:

        constraints = [

            models.UniqueConstraint(
                fields=["tenant", "name"],
                name="unique_biometric_connection_name",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    port__gte=1,
                    port__lte=65535,
                ),
                name="valid_biometric_connection_port",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    timeout__gte=1,
                    timeout__lte=60,
                ),
                name="valid_biometric_connection_timeout",
            ),
        ]

    def __str__(self):

        return f"{self.name} ({self.connection_type})"

class BiometricEmployeeMapping(TenantBaseModel):
    essl_employee_code = models.CharField(max_length=100)
    essl_employee_name = models.CharField(max_length=255, blank=True, default="")
    connection = models.ForeignKey("BiometricConnection", on_delete=models.PROTECT, related_name="employee_mappings", null=True, blank=True)
    member = models.ForeignKey("adminapp.Member", on_delete=models.PROTECT, related_name="biometric_mappings", null=True, blank=True)
    staff = models.ForeignKey("adminapp.Staffs", on_delete=models.PROTECT, related_name="biometric_mappings", null=True, blank=True)
    is_active = models.BooleanField(default=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(member__isnull=True) | models.Q(staff__isnull=True), name="biometric_mapping_one_person"),
            models.UniqueConstraint(fields=["tenant", "connection", "essl_employee_code"], name="unique_connection_employee_code"),
            models.UniqueConstraint(fields=["tenant", "essl_employee_code"], condition=models.Q(connection__isnull=True), name="unique_legacy_employee_code"),
        ]

    def __str__(self):
        return f"{self.essl_employee_code} - {self.essl_employee_name}"


class Attendance(TenantBaseModel):
    biometric_mapping = models.ForeignKey("BiometricEmployeeMapping", on_delete=models.SET_NULL, null=True, blank=True, related_name="attendance_records")
    device = models.ForeignKey("adminapp.BiometricDevice", on_delete=models.PROTECT, null=True, blank=True, related_name="attendance_records")
    essl_employee_code = models.CharField(max_length=100)
    punch_time = models.DateTimeField()
    punch_type = models.CharField(max_length=30, blank=True, default="")
    raw_data = models.JSONField(default=dict, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="biometric_attendance_records", null=True, blank=True)
    connection = models.ForeignKey("BiometricConnection", on_delete=models.PROTECT, related_name="historical_attendance_records", null=True, blank=True)
    configuration_version = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-punch_time"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "device", "essl_employee_code", "punch_time", "punch_type"], name="unique_device_employee_punch"),
            models.UniqueConstraint(fields=["tenant", "essl_employee_code", "punch_time"], condition=models.Q(device__isnull=True), name="unique_legacy_employee_punch"),
        ]
        indexes = [
            models.Index(fields=["tenant", "punch_time"], name="att_tenant_punch_idx"),
            models.Index(fields=["tenant", "essl_employee_code", "punch_time"], name="att_tenant_emp_time_idx"),
            models.Index(fields=["tenant", "device", "punch_time"], name="att_device_punch_idx"),
        ]

    def __str__(self):
        return f"{self.essl_employee_code} - {self.punch_time}"


class BiometricDevice(TenantBaseModel):

    CONNECTION_CHOICES = [
        ("SOAP", "eSSL SOAP"),
        ("TCP", "Direct TCP/IP"),
        ("ISAPI", "Hikvision ISAPI"),
    ]

    name = models.CharField(
        max_length=150
    )

    serial_number = models.CharField(
        max_length=150
    )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="biometric_devices",
        null=True,
        blank=True,
    )

    connection = models.ForeignKey(
        "BiometricConnection",
        on_delete=models.PROTECT,
        related_name="devices",
        null=True,
        blank=True,
    )

    location = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )

    external_device_name = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )

    time_zone = models.CharField(
        max_length=20,
        default="330",
    )

    connection_type = models.CharField(
        max_length=10,
        choices=CONNECTION_CHOICES,
        default="SOAP",
    )

    ip_address = models.GenericIPAddressField(
        protocol="IPv4",
        null=True,
        blank=True,
    )

    port = models.PositiveIntegerField(
        default=4370
    )

    is_attendance_device = models.BooleanField(
        default=False
    )

    is_active = models.BooleanField(
        default=True
    )

    last_synced_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    is_deleted = models.BooleanField(
        default=False,
        db_index=True,
    )

    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    is_verified = models.BooleanField(
        default=False
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    configuration_version = models.PositiveIntegerField(
        default=1
    )

    configuration_started_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:

        constraints = [

            models.UniqueConstraint(
                fields=["tenant", "serial_number"],
                name="unique_biometric_serial_per_tenant",
            ),
        ]

    def __str__(self):

        return f"{self.name} ({self.serial_number})"

class Payment(TenantBaseModel):
    member = models.ForeignKey(Member,on_delete=models.CASCADE,null=True,blank=True)
    staff = models.ForeignKey(Staffs,on_delete=models.CASCADE,null=True,blank=True)
    PAYMENT_METHOD_CHOICES = [
        ("Cash", "Cash"),
        ("Card", "Card"),
        ("UPI", "UPI"),
        ("Wallet", " Wallet"),]
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_date = models.DateField()
    payment_method = models.CharField(max_length=50,choices=PAYMENT_METHOD_CHOICES,blank=True,null=True)
    payment_type = models.CharField(max_length=100,blank=True,null=True)

class Expense(TenantBaseModel):

    CATEGORY_CHOICES = [
        ("salary", "Salary"),
        ("rent", "Rent"),
        ("utilities", "Utilities"),
        ("maintenance", "Maintenance"),
        ("marketing", "Marketing"),
        ("equipment", "Equipment"),
        ("misc", "Miscellaneous"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("cash", "Cash"),
        ("upi", "UPI"),
        ("card", "Card"),
        ("bank", "Bank Transfer"),
    ]
    title = models.CharField(max_length=100)
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True, null=True)
    category = models.CharField(max_length=50,choices=CATEGORY_CHOICES)
    description = models.TextField(blank=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=5)
    payment_method = models.CharField(max_length=20,choices=PAYMENT_METHOD_CHOICES,default="cash")
    date = models.DateField()
    is_system_generated = models.BooleanField(default=False)
    branch = models.ForeignKey(Branch,on_delete=models.CASCADE,related_name="expenses",null=True,blank=True)



class Income(TenantBaseModel):

    CATEGORY_CHOICES = [
        ("membership", "Membership Fee"),
        ("product_sale", "Product Sale"),
        ("registration", "Registration Fee"),
        ("other", "Other"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("cash", "Cash"),
        ("upi", "UPI"),
        ("card", "Card"),
        ("bank", "Bank Transfer"),
    ]
    member = models.ForeignKey(Member,on_delete=models.SET_NULL,null=True,blank=True)
    title = models.CharField(max_length=100)
    name = models.CharField(max_length=100, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    category = models.CharField(max_length=50,choices=CATEGORY_CHOICES)
    description = models.TextField(blank=True,null=True)
    amount = models.DecimalField(max_digits=10,decimal_places=2)
    payment_method = models.CharField(max_length=20,choices=PAYMENT_METHOD_CHOICES,default="cash")
    date = models.DateTimeField(auto_now_add=True)
    is_system_generated = models.BooleanField(default=False)
    branch = models.ForeignKey(Branch,on_delete=models.CASCADE,related_name="incomes",null=True,blank=True)

class Product(TenantBaseModel):
    name = models.CharField(max_length=255)
    CATEGORY_CHOICES = [
        ("supplements", "Supplements"),
        ("equipment", "Equipment"),
        ("accessories", "Gym Accessories"),
        ("apparel", "Gym Apparel"),
        ("nutrition", "Nutrition & Drinks"),
        ("other", "Other"),
    ]
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.IntegerField(default=0)
    category = models.CharField(max_length=50,choices=CATEGORY_CHOICES,default="supplements")
    image = CloudinaryField("image",blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    branch = models.ForeignKey("Branch",on_delete=models.CASCADE,related_name="products",null=True,blank=True)


class Sales_product(TenantBaseModel):
    member = models.ForeignKey(Member,on_delete=models.SET_NULL,null=True,blank=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10,decimal_places=2)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    sold_at = models.DateTimeField(auto_now_add=True)
    payment_method = models.CharField(max_length=20, default="cash")
    branch = models.ForeignKey(Branch,on_delete=models.CASCADE,related_name="product_sales",null=True,blank=True)

class Enquiry(TenantBaseModel):
    name = models.CharField(max_length=255, null=True, blank=True)
    phone = models.CharField(max_length=20)
    plan=models.CharField(max_length=100, null=True, blank=True)
    date = models.CharField(max_length=50, blank=True, null=True)
    branch = models.ForeignKey("Branch",on_delete=models.CASCADE,related_name="enquiries",null=True,blank=True,)

class GymEquipment(TenantBaseModel):
    name = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(default=1)
    weight = models.DecimalField(max_digits=6,decimal_places=2,null=True,blank=True)
    is_available = models.BooleanField(default=True)
    branch = models.ForeignKey("Branch",on_delete=models.CASCADE,related_name="gym_equipment",null=True,blank=True,)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.weight:
            return f"{self.name} - {self.weight} kg"
        return self.name


class WorkoutTemplate(models.Model):
    LEVEL_CHOICES = [
        ("BEGINNER", "Beginner"),
        ("INTERMEDIATE", "Intermediate"),
        ("ADVANCED", "Advanced"),
    ]

    tenant = models.ForeignKey("Tenant",on_delete=models.CASCADE)
    name = models.CharField(max_length=150)
    level = models.CharField(max_length=20,choices=LEVEL_CHOICES)
    goal = models.CharField(max_length=100,blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.level})"


class WorkoutDay(models.Model):
    template = models.ForeignKey(WorkoutTemplate,on_delete=models.CASCADE,related_name="days")
    day_number = models.PositiveIntegerField()
    name = models.CharField(max_length=150)
    exercises = models.JSONField(default=list)

    class Meta:
        ordering = ["day_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "day_number"],
                name="unique_workout_template_day"
            )
        ]


class MemberWorkoutPlan(models.Model):
    member = models.ForeignKey("Member",on_delete=models.CASCADE)
    template = models.ForeignKey(WorkoutTemplate,on_delete=models.PROTECT)
    current_day = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["member"],
                condition=Q(is_active=True),
                name="unique_active_member_workout"
            )
        ]


class WorkoutWhatsAppLog(models.Model):
    member = models.ForeignKey("Member",on_delete=models.CASCADE)
    workout_date = models.DateField()
    workout_day = models.ForeignKey(WorkoutDay,on_delete=models.PROTECT)
    status = models.CharField(max_length=20,default="PENDING")
    twilio_message_sid = models.CharField(max_length=100,blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["member", "workout_date"],
                name="unique_daily_workout_whatsapp"
            )
        ]
