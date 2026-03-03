from pyexpat.errors import messages
from django.shortcuts import render,redirect,get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.core.paginator import Paginator


from .models import User, Contact, Item,Category, Booking
from django.http import HttpResponseBadRequest, JsonResponse, HttpResponse
from django.utils import timezone
from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.conf import settings
import razorpay

    # Create your views here.
def home(request):
        featured_items = Item.objects.all().order_by('-id')[:6]

        return render(request, 'home.html', {
            'featured_items': featured_items
        })

    

def contacts(request):  
        return render(request, 'contacts.html')

from django.db.models import Q
from django.core.paginator import Paginator

def item_listing(request):
        items = Item.objects.select_related('category', 'owner').all().order_by('-id')
        categories = Category.objects.all()

        search_query = request.GET.get('q')
        category_id = request.GET.get('category')
        min_price = request.GET.get('min_price')
        max_price = request.GET.get('max_price') 
        availability = request.GET.get('availability')

        # 🔍 SEARCH (Title, Description, Category, Location)
        if search_query:
            items = items.filter(
                Q(title__icontains=search_query) |
                Q(description__icontains=search_query) |
                Q(location__icontains=search_query) |
                Q(category__name__icontains=search_query)  
            )

        # 📂 Category filter
        if category_id:
            items = items.filter(category_id=category_id)

        # 💰 Price filter
        if min_price:
            items = items.filter(price_per_day__gte=min_price)

        if max_price:
            items = items.filter(price_per_day__lte=max_price)

        # 📦 Availability filter (kept safe)
        if availability == "available":
            items = items.filter(is_available=True)
        elif availability == "rented":
            items = items.filter(is_available=False)

        paginator = Paginator(items, 9)
        page_number = request.GET.get('page')
        page_obj = paginator.get_page(page_number)

        return render(request, 'item_listing.html', {
            'items': page_obj,
            'categories': categories,
            'search_query': search_query  # optional but useful
        })
    
        
def delogin(request):
        if request.method == 'POST':
            user = authenticate(
                username=request.POST['username'],
                password=request.POST['password']
            )
            if user:
                login(request, user)
                return redirect('/')
            return redirect('/login/')
        return render(request, 'login.html')

def register(request):
        if request.method == 'POST':
            user = User.objects.create_user(
                username=request.POST['username'],
                email=request.POST['email'],
                password=request.POST['password']
            )
            user.first_name = request.POST['name']
            user.save()
            return redirect('/login/')
        return render(request,'register.html')

def Logout(request):
        logout(request)
    
        return redirect('/')


def single_item(request):  
        return render(request, 'single_item.html')

def blog(request):  
        return render(request, 'blog.html')

def blog_grid(request):  
        return render(request, 'blog_grid.html')

def contact(request):
    if request.method == "POST":
            first_name = request.POST["first_name"]
            last_name  = request.POST["last_name"]
            email      = request.POST["email"]
            phone      = request.POST["phone"]
            subject    = request.POST["subject"]
            message    = request.POST["message"]    
            Contact.objects.create(
                first_name=first_name,
                last_name=last_name,
                email=email,
                phone=phone,
                subject=subject,
                message=message
            )
            return redirect('/contact/')
    return render(request, 'contact.html')



def item_detail(request, id):
        item = get_object_or_404(Item, id=id)

        return render(request, "item_detail.html", {"item": item})




    # Auto expire pending bookings
def expire_old_bookings():
        Booking.objects.filter(
            status="pending",
            expires_at__lt=timezone.now()
        ).update(status="expired")

    # Check availability
def check_availability(item, start_date, end_date):

        expire_old_bookings()

        return not Booking.objects.filter(
            item=item,
            start_date__lte=end_date,
            end_date__gte=start_date
        ).filter(
            Q(status="confirmed") |
            Q(status="pending", expires_at__gt=timezone.now())
        ).exists()

def get_booked_dates(request, item_id):

        
        expire_old_bookings()

        item = get_object_or_404(Item, id=item_id)

        bookings = item.bookings.filter(
            Q(status="confirmed") |
            Q(status="pending", expires_at__gt=timezone.now())
        )

        data = []
        for booking in bookings:
            data.append({
                "start": booking.start_date.strftime("%Y-%m-%d"),
                "end": booking.end_date.strftime("%Y-%m-%d"),
            })

        return JsonResponse(data, safe=False)
    # Product detail page
def product_detail(request, item_id):
        expire_old_bookings()
        item = get_object_or_404(Item, id=item_id)
        return render(request, "item_detail.html", {"item": item})


    # Get blocked dates (AJAX)
def get_booked_dates(request, item_id):

        item = get_object_or_404(Item, id=item_id)

        bookings = item.bookings.filter(
            Q(status="confirmed") |
            Q(status="pending", expires_at__gt=timezone.now())
        )

        data = []
        for booking in bookings:
            data.append({
                "start": booking.start_date.strftime("%Y-%m-%d"),
                "end": booking.end_date.strftime("%Y-%m-%d"),
            })

        return JsonResponse(data, safe=False)

    # Add to cart (create pending booking)
@login_required
def add_to_cart(request, item_id):

        if request.method == "POST":

            item = get_object_or_404(Item, id=item_id)

            start_date = request.POST.get("start_date")
            end_date = request.POST.get("end_date")

            if not start_date or not end_date:
                return redirect("product_detail", item_id=item.id)

            start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            end_date = datetime.strptime(end_date, "%Y-%m-%d").date()

            days = (end_date - start_date).days
            total_price = days * item.price_per_day

            if not check_availability(item, start_date, end_date):
                return redirect("product_detail", item_id=item.id)

            Booking.objects.create(
                item=item,
                user=request.user,
                start_date=start_date,
                end_date=end_date,
                total_price=total_price,
                status="pending"
            )

            return redirect("cart")

        return redirect("product_detail", item_id=item_id)

    # Cart page
@login_required
def cart(request):

        expire_old_bookings()

        bookings = Booking.objects.filter(
            user=request.user,
            status="pending"
        )

        grand_total = sum(b.total_price for b in bookings)

        return render(request, "cart.html", {
            "bookings": bookings,
            "grand_total": grand_total
        })


def remove_from_cart(request, booking_id):
        booking = get_object_or_404(
            Booking,
            id=booking_id,
            user=request.user,
            status="pending"
        )
        booking.status = "cancelled"
        booking.save()
        
        return redirect("cart")



from django.contrib.auth.decorators import login_required



@login_required
def pay_now(request):
    bookings = Booking.objects.filter(user=request.user, status='pending')

    if not bookings.exists():
        return redirect('cart')

    # Calculate total amount
    total_amount = sum([b.total_price for b in bookings])

    # Razorpay works in paise
    amount_in_paise = int(total_amount * 100)

    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

    payment = client.order.create({
        "amount": amount_in_paise,
        "currency": "INR",
        "payment_capture": 1
    })

    context = {
        "payment": payment,
        "razorpay_key": settings.RAZORPAY_KEY_ID,
        "amount": total_amount,
    }

    return render(request, "payment.html", context)

@login_required
def payment_success(request):
    payment_id = request.GET.get('payment_id')

    if not payment_id:
        return HttpResponseBadRequest("Payment Failed")

    bookings = Booking.objects.filter(user=request.user, status='pending')

    for booking in bookings:
        booking.status = 'confirmed'
        booking.save()

    return render(request, "payment_success.html")
def faq(request):  
        return render(request, 'faq.html')

def about(request):  
        return render(request, 'about.html')




