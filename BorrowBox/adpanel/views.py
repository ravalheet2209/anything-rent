from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Sum, Count
from app.models import Item, Category, Profile, Booking


# =====================================================
# ACCESS CONTROL HELPERS
# =====================================================

def seller_required(user):
    return user.is_authenticated and user.profile.seller_status == "approved"


def admin_required(user):
    return user.is_authenticated and user.is_superuser


# =====================================================
# USER DASHBOARD (RENT ANALYTICS)
# =====================================================

@login_required
def dashboard(request):

    user = request.user
    bookings = Booking.objects.filter(user=user)

    total_rented = bookings.count()
    active_rentals = bookings.filter(status="confirmed").count()
    total_spend = bookings.aggregate(Sum("total_price"))["total_price__sum"] or 0

    most_category = (
        bookings.values("item__category__name")
        .annotate(count=Count("id"))
        .order_by("-count")
        .first()
    )

    rental_history = bookings.order_by("-created_at")

    return render(request, "dashboard_home.html", {
        "total_rented": total_rented,
        "active_rentals": active_rentals,
        "total_spend": total_spend,
        "most_category": most_category,
        "rental_history": rental_history,
    })


# =====================================================
# SELLER DASHBOARD (EARNINGS)
# =====================================================

@login_required
@user_passes_test(seller_required)
def owner_dashboard(request):

    items = Item.objects.filter(owner=request.user)

    bookings = Booking.objects.filter(
        item__owner=request.user
    ).select_related("item", "user", "user__profile").order_by("-created_at")

    total_items = items.count()
    total_bookings = bookings.count()
    total_earnings = bookings.aggregate(Sum("total_price"))["total_price__sum"] or 0
    active_orders = bookings.filter(status="confirmed").count()

    return render(request, "owner_dashboard.html", {
        "total_items": total_items,
        "total_bookings": total_bookings,
        "total_earnings": total_earnings,
        "active_orders": active_orders,
        "bookings": bookings,
    })


# =====================================================
# ADMIN DASHBOARD
# =====================================================

@login_required
@user_passes_test(admin_required)
def admin_dashboard(request):

    total_users = User.objects.count()
    total_items = Item.objects.count()
    total_categories = Category.objects.count()
    pending_sellers = Profile.objects.filter(seller_status="pending").count()

    return render(request, "admin_dashboard.html", {
        "total_users": total_users,
        "total_items": total_items,
        "total_categories": total_categories,
        "pending_sellers": pending_sellers,
    })


# =====================================================
# ADMIN USER MANAGEMENT
# =====================================================

@login_required
@user_passes_test(admin_required)
def admin_users(request):

    users = User.objects.all().order_by("-date_joined")

    return render(request, "admin_users.html", {
        "users": users
    })



@login_required
@user_passes_test(admin_required)
def admin_user_detail(request, user_id):

    user = get_object_or_404(User, id=user_id)

    # Seller Data
    items_listed = Item.objects.filter(owner=user)
    seller_bookings = Booking.objects.filter(item__owner=user)

    total_items_listed = items_listed.count()
    total_earnings = seller_bookings.aggregate(Sum("total_price"))["total_price__sum"] or 0

    # Renter Data
    user_bookings = Booking.objects.filter(user=user)

    total_rented = user_bookings.count()
    total_spent = user_bookings.aggregate(Sum("total_price"))["total_price__sum"] or 0
    active_rentals = user_bookings.filter(status="confirmed").count()

    return render(request, "admin_user_detail.html", {
        "user_obj": user,
        "items_listed": items_listed,
        "seller_bookings": seller_bookings,
        "total_items_listed": total_items_listed,
        "total_earnings": total_earnings,
        "total_rented": total_rented,
        "total_spent": total_spent,
        "active_rentals": active_rentals,
        "user_bookings": user_bookings,
    })


# =====================================================
# PROFILE
# =====================================================

@login_required
def profile(request):

    if request.method == "POST":
        user = request.user
        profile = user.profile

        user.first_name = request.POST.get("first_name")
        user.email = request.POST.get("email")
        profile.phone = request.POST.get("phone")
        profile.address = request.POST.get("address")

        user.save()
        profile.save()

        messages.success(request, "Profile updated successfully!")
        return redirect("adpanel:profile")

    return render(request, "profile.html")


# =====================================================
# SELLER REQUEST
# =====================================================

@login_required
def request_seller(request):

    profile = request.user.profile

    if profile.seller_status in ["none", "rejected"]:
        profile.seller_status = "pending"
        profile.save()
        messages.success(request, "Seller request submitted!")

    return redirect("adpanel:profile")


# =====================================================
# ADMIN SELLER APPROVAL
# =====================================================

@login_required
@user_passes_test(admin_required)
def admin_seller_requests(request):

    pending_profiles = Profile.objects.filter(seller_status="pending")

    return render(request, "admin_seller_requests.html", {
        "pending_profiles": pending_profiles
    })


@login_required
@user_passes_test(admin_required)
def approve_seller(request, user_id):

    profile = get_object_or_404(Profile, user__id=user_id)
    profile.seller_status = "approved"
    profile.is_seller = True
    profile.save()

    return redirect("adpanel:admin_seller_requests")


@login_required
@user_passes_test(admin_required)
def reject_seller(request, user_id):

    profile = get_object_or_404(Profile, user__id=user_id)
    profile.seller_status = "rejected"
    profile.is_seller = False
    profile.save()

    return redirect("adpanel:admin_seller_requests")


# =====================================================
# CATEGORY MANAGEMENT (ADMIN)
# =====================================================

@login_required
@user_passes_test(admin_required)
def admin_categories(request):

    categories = Category.objects.all()

    return render(request, "admin_categories.html", {
        "categories": categories
    })


@login_required
@user_passes_test(admin_required)
def add_category(request):

    if request.method == "POST":
        name = request.POST.get("name")
        Category.objects.create(name=name)
        messages.success(request, "Category added successfully!")

    return redirect("adpanel:admin_categories")


@login_required
@user_passes_test(admin_required)
def delete_category(request, id):

    category = get_object_or_404(Category, id=id)
    category.delete()

    messages.success(request, "Category deleted!")
    return redirect("adpanel:admin_categories")


# =====================================================
# ITEM MANAGEMENT (SELLER)
# =====================================================

@login_required
@user_passes_test(seller_required)
def my_items(request):

    items = Item.objects.filter(owner=request.user)

    return render(request, "my_items.html", {
        "items": items
    })


@login_required
@user_passes_test(seller_required)
def add_item(request):

    categories = Category.objects.all()

    if request.method == "POST":

        Item.objects.create(
            owner=request.user,
            title=request.POST.get("title"),
            description=request.POST.get("description"),
            category=Category.objects.get(id=request.POST.get("category")),
            price_per_day=request.POST.get("price_per_day"),
            location=request.POST.get("location"),
            image=request.FILES.get("image"),
        )

        messages.success(request, "Item added successfully!")
        return redirect("adpanel:my_items")

    return render(request, "add_item.html", {
        "categories": categories
    })


@login_required
@user_passes_test(seller_required)
def edit_item(request, id):

    item = get_object_or_404(Item, id=id, owner=request.user)
    categories = Category.objects.all()

    if request.method == "POST":

        item.title = request.POST.get("title")
        item.description = request.POST.get("description")
        item.price_per_day = request.POST.get("price_per_day")
        item.location = request.POST.get("location")
        item.category = Category.objects.get(id=request.POST.get("category"))

        if request.FILES.get("image"):
            item.image = request.FILES.get("image")

        item.save()

        messages.success(request, "Item updated successfully!")
        return redirect("adpanel:my_items")

    return render(request, "edit_item.html", {
        "item": item,
        "categories": categories
    })


@login_required
@user_passes_test(seller_required)
def delete_item(request, id):

    item = get_object_or_404(Item, id=id, owner=request.user)
    item.delete()

    messages.success(request, "Item deleted successfully!")
    return redirect("adpanel:my_items")


# =====================================================
# ADMIN BOOKING PANEL
# =====================================================

@login_required
@user_passes_test(admin_required)
def admin_bookings(request):

    bookings = Booking.objects.all().order_by("-created_at")

    return render(request, "admin_bookings.html", {
        "bookings": bookings
    })

