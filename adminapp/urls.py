from django.urls import path
from django.conf.urls.static import static
from alreem import settings
from . import views
from . import superadmin_views

urlpatterns = [

    path("admin_login/", views.admin_login, name="admin_login/"),
    path("admin_profile_view/", views.admin_profile_view, name="admin_profile_view/"),
    path("change_password/", views.change_password, name="change_password/"),

    path('members/', views.get_members, name='get_members'),
    path('members/create/', views.create_member, name='create_member'),
    path("members/get_payments/",views.get_payments,name="get_payments"),
    path('members/<str:member_id>/', views.get_member, name='get_member'),
    path('members/<str:member_id>/update/', views.update_member, name='update_member'),
    path('members/<str:member_id>/delete/', views.delete_member, name='delete_member'),

    path('plans/', views.get_plans, name='get_plans'),
    path('plans/create/', views.create_plan, name='create_plan'),
    path('plans/<int:plan_id>/update/', views.update_plan, name='update_plan'),
    path('plans/<int:plan_id>/delete/', views.delete_plan, name='delete_plan'),

    path('branches/', views.get_branches, name='get_branches'),
    path('branches/create/', views.create_branch, name='create_branch'),
    path('get_branch_members/<int:branch_id>/', views.get_branch_members, name='get_branch_members'),
    path('branches/<int:branch_id>/update/', views.update_branch, name='update_branch'),
    path('branches/<int:branch_id>/delete/', views.delete_branch, name='delete_branch'),

    path('dashboard/', views.get_dashboard_stats,name="get_dashboard_stats"),

    path('members/pause/<str:member_id>/',views.pause_member,name="pause_member"),
    path('members/resume/<str:member_id>/',views.resume_member, name="resume_member"),
    path('members/<str:member_id>/renew/', views.renew_member, name='renew_member'),

    # path('view_expenses/', views.view_expenses, name='view_expenses'),

    path('blocked_members/', views.get_blocked_members, name='blocked_members'),
    path("expiring_soon_members/", views.expiring_soon_members, name='expiring_soon_members'),
    path("expired_members/", views.expired_members, name='expired_members'),

    path('send_whatsapp/<str:member_id>/', views.send_whatsapp, name='send_whatsapp'),

    path("products/", views.get_products,name="get_products"),
    path("products/create/", views.create_product,name="create_product"),
    path("products/update/<int:product_id>/", views.update_product,name="update_product"),
    path("products/delete/<int:product_id>/", views.delete_product,name="delete_product"),

    path("sell_product/", views.sell_product,name="sell_product"),
    path("sales_list/", views.sales_list,name="sales_list"),
    path("one_sale/<int:sale_id>/", views.one_sale,name="one_sale"),
    path("validate_member/<str:member_id>/", views.validate_member,name="validate_member"),

    path("staff/create/", views.create_staff,name="create_staff"),
    path("staff/get/", views.get_staffs,name="get_staffs"),
    path("staff/get/<int:staff_id>/", views.get_staff,name="get_single_staffs"),
    path("staff/update/<int:id>/", views.update_staff,name="update_staff"),
    path("staff/delete/<int:staff_id>/", views.delete_staff,name="delete_staff"),

    path('member/<str:member_id>/payments/add/', views.add_member_payment,name="add_member_payment"),
    path('staff/<int:staff_id>/payments/add/', views.add_staff_payment,name="add_staff_payment"),

    path("add_enquiries/",views.add_enquiry,name="enquiry"),
    path("enquiries/",views.view_enquiry,name="enquiry"),
    path("enquiries/<int:enquiry_id>/delete/", views.delete_enquiry, name="delete_enquiry"),

    path("all_expenses/",views.expenses, name="all_expenses"),
    path("add_expense/",views.add_expense ,name="add_expense"),
    path("add_income/",views.add_income, name="add_income"),
    path("all_incomes/",views.incomes, name="all_incomes"),
    path("income_by_category/",views.income_by_category, name="income_by_members"),

    path("expense_by_category/",views.expense_by_category,name="expense_by_category"),
    path("profit_loss_report/",views.profit_loss_report,name="profit_loss_report"),

    path("gym-equipment/",views.list_gym_equipment,name="list_gym_equipment",),
    path("gym-equipment/create/",views.create_gym_equipment,name="create_gym_equipment",),
    path("gym-equipment/<int:equipment_id>/",views.retrieve_gym_equipment,name="retrieve_gym_equipment",),
    path("gym-equipment/<int:equipment_id>/update/",views.update_gym_equipment,name="update_gym_equipment", ),
    path("gym-equipment/<int:equipment_id>/delete/",views.delete_gym_equipment,name="delete_gym_equipment",),

    path("generate-diet/",views.generate_diet,name="generate-diet"),
    path("generate_workout/",views.generate_workout,name="generate_workout"),
    path("workout/<str:member_id>/complete/",views.complete_workout_day,name="complete_workout_day"),


    # =================================================
    # SUPER ADMIN DASHBOARD
    # =================================================

    path(
        "superadmin/dashboard/",superadmin_views.superadmin_dashboard,name="superadmin_dashboard"
    ),

    # =================================================
    # COMPANY MANAGEMENT
    # =================================================

    path(
        "superadmin/companies/",
        superadmin_views.superadmin_companies,
        name="superadmin_companies"
    ),

    path(
        "superadmin/companies/<int:tenant_id>/",
        superadmin_views.superadmin_company_details,
        name="superadmin_company_details"
    ),

    # =================================================
    # TRIAL MANAGEMENT
    # =================================================

    path(
        "superadmin/companies/<int:tenant_id>/extend/",
        superadmin_views.superadmin_extend_trial,
        name="superadmin_extend_trial"
    ),

    path(
        "superadmin/companies/<int:tenant_id>/cancel/",
        superadmin_views.superadmin_cancel_trial,
        name="superadmin_cancel_trial"
    ),

    path(
        "superadmin/companies/<int:tenant_id>/reactivate/",
        superadmin_views.superadmin_reactivate_trial,
        name="superadmin_reactivate_trial"
    ),

    # =================================================
    # COMPANY ACCESS MANAGEMENT
    # =================================================

    path(
        "superadmin/companies/<int:tenant_id>/deactivate/",
        superadmin_views.superadmin_deactivate_company,
        name="superadmin_deactivate_company"
    ),

    path(
        "superadmin/companies/<int:tenant_id>/activate/",
        superadmin_views.superadmin_activate_company,
        name="superadmin_activate_company"
    ),

    path(
        "superadmin/companies/<int:tenant_id>/delete/",
        superadmin_views.superadmin_delete_company,
        name="superadmin_delete_company"
    ),

    # =================================================
    # TENANT USER LOGIN DETAILS
    # =================================================

    path(
        "superadmin/users/",
        superadmin_views.superadmin_users,
        name="superadmin_users"
    ),
    
]
