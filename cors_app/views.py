from django.shortcuts import render, redirect
from django.contrib.auth import get_user_model
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login,logout
from.models import *
from django.contrib import messages
# from django.contrib.auth.models import User
from cors_app.models import User
from django.shortcuts import render, get_object_or_404
from django.utils import timezone
from pytz import timezone as pytz_timezone
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.http import HttpResponse
import base64
import csv
import datetime
from datetime import datetime,timedelta
from django.db.models import Q
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Count

from datetime import datetime, timedelta
from django.db.models import Count
from django.db.models.functions import Cast
from django.db.models import DateField
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login
from django.urls import reverse

from .models import (
    CorsAppGdcDataBackup,
    CorsAppCentreData,
    CorsAppCorsInventoryForOther,
    User
)


def login_views(request):
    today = datetime.now()
    six_months_ago = today - timedelta(days=180)

    # ============================
    # 1. Last 6 months inspections
    # ============================
    last_six_months_data = (
        CorsAppGdcDataBackup.objects
        .annotate(visit_date=Cast('last_date_of_gdc_visit', DateField()))
        .filter(visit_date__gte=six_months_ago, visit_date__lte=today)
        .values('corsid')
    )

    result = (
        CorsAppCentreData.objects.filter(corsid__in=last_six_months_data)
        .values('gdc_username')
        .annotate(corsid_count=Count('corsid'))
        .order_by('-corsid_count')
    )

    # ============================
    # 2. All inspections till date
    # ============================
    alldata = (
        CorsAppCentreData.objects.filter(
            corsid__in=CorsAppGdcDataBackup.objects.all().values('corsid')
        )
        .values('gdc_username')
        .annotate(corsid_count=Count('corsid'))
        .order_by('-corsid_count')
    )
    alldata_dict = {item['gdc_username']: item['corsid_count'] for item in alldata}

    # ============================
    # 3. Benchmark (Target count)
    # ============================
    benchmark_data = CorsAppCentreData.objects.values('gdc_username').annotate(total_count=Count('gdc_username'))
    benchmark_dict = {item['gdc_username']: item['total_count'] for item in benchmark_data}

    # ============================
    # 4. Final Result GD-wise
    # ============================
    final_result = []
    gd_users = User.objects.filter(gdc=True)

    for user in gd_users:
        gdc_username = user.username
        corsid_count = next((item['corsid_count'] for item in result if item['gdc_username'] == gdc_username), 0)
        alldata_count = alldata_dict.get(gdc_username, 0)
        total_benchmark_count = benchmark_dict.get(gdc_username, 0)

        cors_inventory_count = CorsAppCorsInventoryForOther.objects.filter(gdc_username=gdc_username).count()

        final_result.append({
            'gdc_username': gdc_username,
            'corsid_count': corsid_count,              # ✅ Inspected in last 6 months
            'alldata_count': alldata_count,            # ✅ Inspected till date
            'total_benchmark_count': total_benchmark_count,  # ✅ Target
            'cors_inventory_count': cors_inventory_count     # ✅ Other dept
        })

    # Save in session (if needed for CSV download)
    request.session['final_result'] = final_result

    # ============================
    # 5. Handle Login POST
    # ============================
    if request.method == 'POST':
        user_type = request.POST.get('user_type')
        print(user_type)
        username = request.POST.get('username')
        print(username)
        password = request.POST.get('password')
        print(password)
        user = None
        error_message = 'Invalid username, password, or user type'

        if user_type == 'control_centre':
            user = authenticate(request, username=username, password=password)
            if user and user.controlcentre:
                if user.is_approved:
                    login(request, user)
                    request.session['user_id'] = user.id
                    return redirect(reverse('control_centre_dashboard'))
                else:
                    error_message = 'Your account is awaiting approval.'
        elif user_type == 'vendor':
            user = authenticate(request, username=username, password=password)
            if user and user.vendor:
                if user.is_approved:
                    login(request, user)
                    request.session['user_id'] = user.id
                    return redirect(reverse('vender_dashboard'))
                else:
                    error_message = 'Your account is awaiting approval.'
        elif user_type == 'gdc':
            user = authenticate(request, username=username, password=password)
            if user and user.gdc:
                if user.is_approved:
                    login(request, user)
                    request.session['user_id'] = user.id
                    return redirect(reverse('gdc_dashboard'))
                else:
                    error_message = 'Your account is awaiting approval.'
        elif user_type == 'gd_director':
                    user = authenticate(request, username=username, password=password)
                    if user.is_approved:
                        login(request, user)
                        request.session['user_id'] = user.id
                        return redirect(reverse('directordashbaord'))
                    else:
                        error_message = 'Your account is awaiting approval.'

        return render(request, 'login.html', {
            'error': error_message,
            'gd_users': gd_users,
            'results': final_result
        })

    # ============================
    # 6. GET request → Show Report
    # ============================
    return render(request, 'login.html', {
        'gd_users': gd_users,
        'results': final_result
    })





def download_table_csv(request):
    final_result = request.session.get('final_result', [])
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="cors_data.csv"'
    writer = csv.writer(response)
    writer.writerow(['GD NAME', 'Target' , 'NO OF CORS (Inspected In Last Month)', 'NO OF CORS (Inspected Till Date)','NO OF CORS OTHER DEPARMENT (Inspected Till Date)'])
    for item in final_result:
        writer.writerow([item['gdc_username'],item['total_benchmark_count'], item['corsid_count'], item['alldata_count'],item['cors_inventory_count']])
    return response

def signup(request):
    if request.method == 'POST':
        user_type = request.POST.get('user_type')
        username = request.POST.get('username')
        password = request.POST.get('password')
        email = request.POST.get('email')
        mobile_no = request.POST.get('mobile_no')
        User = get_user_model()

        if User.objects.filter(username=username).exists():
            error_message = 'This username already exists'
            return render(request, 'signup.html', {'error': error_message})

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            mobileno=mobile_no,
            is_approved=False  
        )

        if user_type == 'control_centre':
            user.controlcentre = True
        elif user_type == 'vendor':
            user.vendor = True
        elif user_type == 'gdc':
            user.gdc = True

        user.save()
        return redirect('signup')

    return render(request, 'signup.html')


@user_passes_test(lambda u: u.is_superuser)  # Ensure only superusers can access this view
def approve_users(request):
    User = get_user_model()
    users = User.objects.all()

    if request.method == 'POST':
        user_id = request.POST.get('user_id')
        user = User.objects.get(id=user_id)
        user.is_approved = not user.is_approved  # Toggle the approved status
        user.save()
        return redirect('approve_users')

    return render(request, 'approve_users.html', {'users': users})


def logout_view(request):
    logout(request)
    return redirect('/')



def forgot_password(request):
    gdc_user = User.objects.filter(Q(gdc=True)|Q(vendor=True))
    if request.method == 'POST':
        username = request.POST.get('username')
        current_password = request.POST.get('current_password')
        new_password = request.POST.get('new_password')

        try:
            user = User.objects.get(username=username)
            if check_password(current_password, user.password):
                user.set_password(new_password)
                user.save()
                return render(request, 'forgot_password.html', {'success': 'Password has been changed successfully','gdc_user':gdc_user})
            else:
                return render(request, 'forgot_password.html', {'error': 'Incorrect current password','gdc_user':gdc_user})
        except User.DoesNotExist:
            return render(request, 'forgot_password.html', {'error': 'Username not found','gdc_user':gdc_user})
    return render(request, 'forgot_password.html',{'gdc_user':gdc_user})

@login_required(login_url='/')
def vender_dashboard(request):
    query = request.POST.get('searchdata', '')
    request.session['query'] = query
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username
    user_data = CorsAppCentreData.objects.filter(vendor_username=username).values_list('corsid', flat=True)
    vendor_data = CorsAppVendorData.objects.filter(corsid__in=user_data)
    if query:
        vendor_data = vendor_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
        
    return render(request, 'vendor.html', {'vendor_data': vendor_data})


@login_required(login_url='/')
def vendardownload_csv(request):
    query = request.session.get('query')
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username
    user_data = CorsAppCentreData.objects.filter(vendor_username=username).values_list('corsid', flat=True)
    vendor_data = CorsAppVendorData.objects.filter(corsid__in=user_data)
    if query:
        vendor_data = vendor_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
        

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="vendor_data.csv"'

    writer = csv.writer(response)
 
    writer.writerow([
        'CORS ID', 'Site Name', 'State', 'Date of Monumentation', 'Date of Installation', 'Station Status', 
        'Antenna Type and Serial No.', 'Date of Installation of Antenna', 'Offset Parameter of Antenna', 
        'Height of Bottom of Antenna from Base of Pillar (cm)', 'Height of Bottom of Antenna from Top of Base Plate (cm)', 
        'Height of Bottom of Antenna from Solar Panel Lower Angle Bottom (cm)', 'Dimension of Pillar (H*W*B) in cm', 
        'Dimension of Pedestal (H*W*B) in cm', 'GNSS Data Logging Interval is 1 second', 'GNSS Data Frequencies', 
        'Electricity Provider Name & Connection No', 'Two No. of Solar Panels (60 W)', 'Serial No. of Solar Panel 1 and 2', 
        '2 No. of Batteries (12V) (DC)', 'Company Name and Serial No. of Batteries', 'Company Name of SIM1 & Mobile No.', 
        'Company Name of SIM2 & Mobile No.', 'Company Name and Serial No. of Broadband', 'Broadband Plan Validity', 
        'Receiver Model name and Serial No.', 'Date of Installation of Receiver and Firmware', 
        'Date of Installation of Radome and Serial No', 'Serial No. of Meteorological Sensor if any', 
        'Date of Installation of Meteorological Sensor', 'Meteorological Sensor Type and Firmware', 
        'Last Date of Site Visit', 'Operation & Maintenance Remark', 'Image East', 'Image West', 'Image North', 
        'Image South','Status'
    ])


    for data in vendor_data:
        writer.writerow([
            data.corsid, data.site_name, data.state_name, data.date_of_monumentation, data.date_of_installation, 
            data.station_status, data.antenna_type_and_serial_no, data.date_of_installation_of_antenna, 
            data.offset_parameter_of_antenna.url if data.offset_parameter_of_antenna else 'No File Available', 
            data.height_of_bottom_of_antenna_from_base_of_pillar, data.height_of_bottom_of_antenna_from_top_of_base_plate, 
            data.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom, data.dimension_of_pillar, 
            data.dimension_of_pedestal, data.logging_interval_of_gnss_data, data.gnss_data_frequencies, 
            data.electricity_provider, data.twonumber_of_solar_panels, data.serial_no_of_solar_panels1and2, 
            data.batteries_12v_2, data.company_name_and_no_of_batteries, data.company_name_of_sim1, 
            data.company_name_of_sim2, 
            data.company_name_and_no_of_broadband, data.broadband_plan_validity, data.receiver_model_name_and_serial_no, 
            data.date_of_installation_of_receiver_and_firmware, data.date_of_installation_of_radome_and_serial_no, 
            data.serial_no_of_meteorological_sensor, data.date_of_installation_of_meteorological_sensor, 
            data.meteorological_sensor_type_and_firmware, data.last_date_of_site_visit, 
            data.operationmaintainanceremark, data.image_east.url if data.image_east else 'No Image Available', 
            data.image_west.url if data.image_west else 'No Image Available', 
            data.image_north.url if data.image_north else 'No Image Available', 
            data.image_south.url if data.image_south else 'No Image Available',
            data.status
        ])

    return response
  
   



@login_required(login_url='/')
def controlcentreform(request):
    # Retrieve the first Controlcentre object
    username_vendor = User.objects.filter(vendor=1)
    username_gdc = User.objects.filter(gdc=1)
    controlcentre_data = CorsAppCentreData.objects.order_by('id').first()  
    if request.method == 'POST':
        current_id = controlcentre_data.id 
        controlcentre_data.coordinates_of_sites_dms_lat = request.POST.get('coordinates_of_sites_dms_lat')
        controlcentre_data.coordinates_of_sites_dms_long = request.POST.get('coordinates_of_sites_dms_long')
        controlcentre_data.coordinates_of_sites_dms_elp_height = request.POST.get('coordinates_of_sites_dms_elp_height')
        controlcentre_data.digi_wr21_ip_dns_gateway_of_alloy_field = request.POST.get('digi_wr21_ip_dns_gateway_of_alloy_field')
        controlcentre_data.digi_username_password = request.POST.get('digi_username_password')
        controlcentre_data.alloy_cc_network_ip = request.POST.get('alloy_cc_network_ip')
        controlcentre_data.alloy_netmask = request.POST.get('alloy_netmask')
        controlcentre_data.alloy_local_wifi_ip = request.POST.get('alloy_local_wifi_ip')
        controlcentre_data.alloy_username_and_password = request.POST.get('alloy_username_and_password')
        controlcentre_data.vendor_username = request.POST.get('vendor_username')
        controlcentre_data.gdc_username = request.POST.get('gdc_username')
        controlcentre_data.save()
        next_controlcentre_data = CorsAppCentreData.objects.filter(id__gt=current_id).order_by('id').first() 
        if next_controlcentre_data:
            controlcentre_data = next_controlcentre_data
    return render(request, 'controlcentreform.html', {'username_vendor': username_vendor,
                                                      'username_gdc': username_gdc,
                                                      'controlcentre_data': controlcentre_data})






@login_required(login_url='/')
def control_centre_dashboard(request):
    query = request.POST.get('searchdata', '')
    request.session['query'] = query
    if query:
        data = CorsAppCentreData.objects.filter(
            Q(state__icontains=query)|
            Q(corsid__icontains=query) |
            Q(site_name__icontains=query) |
            Q(site_code__icontains=query) |
            Q(vendor_username__icontains=query) |
            Q(gdc_username__icontains=query) 
            
        )
        
    else:
        data = CorsAppCentreData.objects.all()
    context = {
        'data':data,
    }
    return render(request,'control_centre.html',context)


def control_centre_dashboard_csv(request):
    query = request.session.get('query')
    
    if query:
        data = CorsAppCentreData.objects.filter(
            Q(state__icontains=query) |
            Q(corsid__icontains=query) |
            Q(site_name__icontains=query) |
            Q(site_code__icontains=query) |
            Q(vendor_username__icontains=query) |
            Q(gdc_username__icontains=query)
        )
    else:
        data = CorsAppCentreData.objects.all()

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="cors_data.csv"'

    writer = csv.writer(response)
    writer.writerow(['CorsID', 'State', 'Site Name', 'Site Code', 'Latitude of Site (DMS)', 'Longitude of Site (DMS)', 'Ellipsoid Height (m)', 'Vendor Username', 'GDC Username','Status'])

    for item in data:
        
        writer.writerow([item.corsid, item.state, item.site_name, item.site_code, item.coordinates_of_sites_dms_lat, item.coordinates_of_sites_dms_long, item.coordinates_of_sites_dms_elp_height, item.vendor_username, item.gdc_username, item.status])

    return response


@login_required(login_url='/')
def edit_controlcentre(request, corsid):
    date = datetime.now()
    username_vendor = User.objects.filter(vendor=1)
    username_gdc = User.objects.filter(gdc=1)
    controlcentre = CorsAppCentreData.objects.get(corsid=corsid)
    if request.method == 'POST':
        controlcentre.coordinates_of_sites_dms_lat = request.POST.get('coordinates_of_sites_dms_lat')
        controlcentre.coordinates_of_sites_dms_long = request.POST.get('coordinates_of_sites_dms_long')
        controlcentre.coordinates_of_sites_dms_elp_height = request.POST.get('coordinates_of_sites_dms_elp_height')
        controlcentre.vendor_username = request.POST.get('vendor_username')
        controlcentre.gdc_username = request.POST.get('gdc_username')
        controlcentre.updatetime=date
        controlcentre.save()
        messages.success(request, 'Successfully updated your data')
        return redirect('control_centre_dashboard')
    return render(request, 'edit_controlcentre.html', {'controlcentre': controlcentre, 'username_vendor': username_vendor, 'username_gdc': username_gdc})



# @login_required(login_url='/')
# def gdc_dashboard(request):
#     query = request.POST.get('searchdata','')
#     request.session['query'] = query
#     user_id = request.session.get('user_id')
#     user = User.objects.get(id=user_id)
#     username = user.username
#     user_data = CorsAppCentreData.objects.filter(gdc_username=username).values_list('corsid', flat=True)
#     gdc_data = CorsAppGdcData.objects.filter(corsid__in=user_data)
#     if query:
#         gdc_data = gdc_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
        
#     return render(request, 'gdc.html', {'gdc_data': gdc_data})

@login_required(login_url='/')
def gdc_dashboard(request):
    query = request.POST.get('searchdata', '')
    request.session['query'] = query
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username
    if username == 'Geodetic & Research Branch':
        user_data = CorsAppCentreData.objects.values('corsid', 'gdc_username')
        corsids = [item['corsid'] for item in user_data]
        gdc_data = CorsAppGdcData.objects.filter(corsid__in=corsids)
        gdc_data_with_username = []
        for data in gdc_data:
            gdc_username = next((item['gdc_username'] for item in user_data if item['corsid'] == data.corsid), None)
            gdc_data_with_username.append({
                'corsid': data.corsid,
                'site_name': data.site_name,
                'state_name': data.state_name,
                'gdc_username': gdc_username,
                'dist_name': data.dist_name,
                'tahsil_name': data.tahsil_name,
                'pin_code': data.pin_code,
                'corson': data.corson,
                'verticality_of_antenna': data.verticality_of_antenna,
                'gdc_name': data.gdc_name,
                'person_of_gdc': data.person_of_gdc,
                'contact_no_of_gdc': data.contact_no_of_gdc,
                'last_date_of_gdc_visit': data.last_date_of_gdc_visit,
                'remark': data.remark,
                'image_east': data.image_east,
                'image_west': data.image_west,
                'image_north': data.image_north,
                'image_south': data.image_south,
                'closeup_image': data.closeup_image,
                'status': data.status,
                'updatetime': data.updatetime,
                'lastupdateby': data.lastupdateby,
                'address': data.address,
                'director_verify_status': data.director_verify_status,
                'dir_remark': data.dir_remark,
                'gnrb_remark': data.gnrb_remark,
            })
        if query:
            gdc_data_with_username = [
                item for item in gdc_data_with_username
                if query.lower() in item['corsid'].lower() or
                query.lower() in item['site_name'].lower() or
                query.lower() in item['state_name'].lower() or
                query.lower() in item['corson'].lower()
            ]

        return render(request, 'gdc.html', {'gdc_data': gdc_data_with_username})
   
    else:
        user_data = CorsAppCentreData.objects.filter(gdc_username=username).values('corsid', 'gdc_username')
        corsids = [item['corsid'] for item in user_data]
        gdc_data = CorsAppGdcData.objects.filter(corsid__in=corsids)
        gdc_data_with_username = []
        for data in gdc_data:
            gdc_username = next((item['gdc_username'] for item in user_data if item['corsid'] == data.corsid), None)
            gdc_data_with_username.append({
                'corsid': data.corsid,
                'site_name': data.site_name,
                'state_name': data.state_name,
                'gdc_username': gdc_username,
                'dist_name': data.dist_name,
                'tahsil_name': data.tahsil_name,
                'pin_code': data.pin_code,
                'corson': data.corson,
                'verticality_of_antenna': data.verticality_of_antenna,
                'gdc_name': data.gdc_name,
                'person_of_gdc': data.person_of_gdc,
                'contact_no_of_gdc': data.contact_no_of_gdc,
                'last_date_of_gdc_visit': data.last_date_of_gdc_visit,
                'remark': data.remark,
                'image_east': data.image_east,
                'image_west': data.image_west,
                'image_north': data.image_north,
                'image_south': data.image_south,
                'closeup_image': data.closeup_image,
                'status': data.status,
                'updatetime': data.updatetime,
                'lastupdateby': data.lastupdateby,
                'address': data.address,
                'director_verify_status': data.director_verify_status,
                'dir_remark': data.dir_remark,
                'gnrb_remark': data.gnrb_remark,
            })
        # if query:
        #     gdc_data_with_username = [
        #         item for item in gdc_data_with_username
        #         if query.lower() in item['corsid'].lower() or
        #         query.lower() in item['site_name'].lower() or
        #         query.lower() in item['state_name'].lower()
        #     ]
        if query:
            gdc_data_with_username = [
                item for item in gdc_data_with_username
                if query.lower() in item['corsid'].lower() or
                query.lower() in item['site_name'].lower() or
                query.lower() in item['state_name'].lower() or
                query.lower() in item['corson'].lower()
            ]
        return render(request, 'gdc.html', {'gdc_data': gdc_data_with_username})
    


# def gdcdownload_csv(request):
#     query = request.session.get('query')
#     user_id = request.session.get('user_id')
#     user = User.objects.get(id=user_id)
#     username = user.username
#     user_data = CorsAppCentreData.objects.filter(gdc_username=username).values_list('corsid', flat=True)
#     gdc_data = CorsAppGdcData.objects.filter(corsid__in=user_data)
    
#     if query:
#         gdc_data = gdc_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
#     writer = csv.writer(response)
#     writer.writerow(['CORS ID', 'State Name', 'Site Name', 'District Name','Tahsil Name','PIN Code','Authorised Person name & Designation','Authorised Person Contact No.','Last Date of Visit','Inspection Remark','Image East Uploaded By The Field Team','Image West Uploaded By The Field Team','Image North Uploaded By The Field Team','Image South Uploaded By The Field Team','Status'])
#     for data in gdc_data:
#         writer.writerow([data.corsid, data.state_name, data.site_name, data.dist_name,data.tahsil_name,data.address,data.pin_code,data.person_of_gdc,data.contact_no_of_gdc,data.last_date_of_gdc_visit,data.remark,
#                         data.image_east.url if data.image_east else 'No Image Available', 
#                         data.image_west.url if data.image_west else 'No Image Available', 
#                         data.image_north.url if data.image_north else 'No Image Available', 
#                         data.image_south.url if data.image_south else 'No Image Available',
#                         data.status
#                     ])
#     return response    


# def gdcdownload_csv(request):
#     user_id = request.session.get('user_id')
#     user = User.objects.get(id=user_id)
#     username = user.username

#     # ✅ Match the same filtering logic as gdc_dashboard
#     if username == 'Geodetic & Research Branch':
#         user_data = CorsAppCentreData.objects.values('corsid', 'gdc_username')
#     else:
#         user_data = CorsAppCentreData.objects.filter(gdc_username=username).values('corsid', 'gdc_username')

#     corsids = [item['corsid'] for item in user_data]
#     gdc_data = CorsAppGdcData.objects.filter(corsid__in=corsids)

#     # ✅ Use the correct session key saved by gdc_dashboard
#     query = request.session.get('query', '').strip()
#     if query:
#         from django.db.models import Q
#         gdc_data = gdc_data.filter(
#             Q(corsid__icontains=query) |
#             Q(site_name__icontains=query) |
#             Q(state_name__icontains=query) |
#             Q(corson__icontains=query)
#         )

#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
#     writer = csv.writer(response)
#     writer.writerow([
#         'CORS ID', 'State Name', 'Site Name', 'District Name',
#         'Tahsil Name', 'Address', 'PIN Code', 'Person of GDC',
#         'Contact No', 'Last Date of Visit', 'Inspection Remark',
#         'Image East', 'Image West', 'Image North', 'Image South', 'Status'
#     ])
#     for data in gdc_data:
#         writer.writerow([
#             data.corsid, data.state_name, data.site_name, data.dist_name,
#             data.tahsil_name, data.address, data.pin_code, data.person_of_gdc,
#             data.contact_no_of_gdc, data.last_date_of_gdc_visit, data.remark,
#             data.image_east.url if data.image_east else 'No Image Available',
#             data.image_west.url if data.image_west else 'No Image Available',
#             data.image_north.url if data.image_north else 'No Image Available',
#             data.image_south.url if data.image_south else 'No Image Available',
#             data.status
#         ])
#     return response




# @login_required(login_url='/')
# def edit_gdc_data(request,corsid):
#     date = datetime.now()
#     gdc_data = get_object_or_404(CorsAppGdcData, corsid=corsid)
#     if request.method =='POST':
#         gdc_data.dist_name = request.POST.get('dist_name')
#         gdc_data.tahsil_name = request.POST.get('tahsil_name')
#         gdc_data.pin_code = request.POST.get('pin_code')
#         gdc_data.gdc_name = request.POST.get('gdc_name')
#         gdc_data.person_of_gdc = request.POST.get('person_of_gdc')
#         gdc_data.contact_no_of_gdc = request.POST.get('contact_no_of_gdc')
#         gdc_data.last_date_of_gdc_visit = request.POST.get('last_date_of_gdc_visit')
#         gdc_data.remark = request.POST.get('remark')
#         gdc_data.updatetime = date
#         if request.FILES.get('image_east'):
#             gdc_data.image_east = request.FILES['image_east']
#         if request.FILES.get('image_west'):
#             gdc_data.image_west = request.FILES['image_west']
#         if request.FILES.get('image_north'):
#             gdc_data.image_north = request.FILES['image_north']
#         if request.FILES.get('image_south'):
#             gdc_data.image_south = request.FILES['image_south']
#         gdc_data.save()
#         messages.success(request, 'Successfully updated your data')
#         return redirect('gdc_dashboard')
#     return render(request,'edit_gdc_data.html',{'gdc_data':gdc_data})


@login_required(login_url='/')
def edit_gdc_data(request,corsid):
    date = datetime.now()
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username
    gdc_data = get_object_or_404(CorsAppGdcData, corsid=corsid)
    gdc_username_entry = CorsAppCentreData.objects.filter(corsid=corsid).first()
    gdc_username = gdc_username_entry.gdc_username if gdc_username_entry else None
    if request.method =='POST':
        gdc_data.dist_name = request.POST.get('dist_name')
        gdc_data.tahsil_name = request.POST.get('tahsil_name')
        gdc_data.address = request.POST.get('address')
        gdc_data.pin_code = request.POST.get('pin_code')
        gdc_data.gdc_name = gdc_username
        gdc_data.corson = request.POST.get('corson') or gdc_data.corson
        gdc_data.verticality_of_antenna = request.POST.get('verticality_of_antenna') or gdc_data.verticality_of_antenna
        gdc_data.person_of_gdc = request.POST.get('person_of_gdc')
        gdc_data.contact_no_of_gdc = request.POST.get('contact_no_of_gdc')
        gdc_data.last_date_of_gdc_visit = request.POST.get('last_date_of_gdc_visit')
        gdc_data.remark = request.POST.get('remark')
        gdc_data.updatetime = date
        gdc_data.lastupdateby = username
        if request.FILES.get('closeup_image'):
            closeup_image = request.FILES['closeup_image']
            new_filename = rename_image(closeup_image.name, gdc_data.corsid, date, 'closeup_image')
            gdc_data.closeup_image.save(new_filename, closeup_image, save=False)
        if request.FILES.get('image_east'):
            image_east = request.FILES['image_east']
            new_filename = rename_image(image_east.name, gdc_data.corsid, date, 'east')
            gdc_data.image_east.save(new_filename, image_east, save=False)
        if request.FILES.get('image_west'):
            image_west = request.FILES['image_west']
            new_filename = rename_image(image_west.name, gdc_data.corsid, date, 'west')
            gdc_data.image_west.save(new_filename, image_west, save=False)
        if request.FILES.get('image_north'):
            image_north = request.FILES['image_north']
            new_filename = rename_image(image_north.name, gdc_data.corsid, date, 'north')
            gdc_data.image_north.save(new_filename, image_north, save=False)
        if request.FILES.get('image_south'):
            image_south = request.FILES['image_south']
            new_filename = rename_image(image_south.name, gdc_data.corsid, date, 'south')
            gdc_data.image_south.save(new_filename, image_south, save=False)
        gdc_data.director_verify_status = 'Unverified'    
        gdc_data.save()
        messages.success(request, 'Successfully updated your data')
        return redirect('gdc_dashboard')
    return render(request,'edit_gdc_data.html',{'gdc_data':gdc_data})



def rename_image(original_filename, corsid, date, direction):
    base_filename = f"{corsid}_{date.strftime('%Y-%m-%d')}_{direction}"
    extension = os.path.splitext(original_filename)[1]
    return f"{base_filename}{extension}"
# def vendor_data(request):
#     all_data = Vendor.objects.all()
#     context = {
#         'all_data':all_data
#     }
#     return render(request,'vendor_data.html',context)



def edit_vendor_data(request, corsid):
    date = datetime.now()
    vendor = get_object_or_404(CorsAppVendorData, corsid=corsid)
    original_corsid = vendor.corsid

    if request.method == 'POST':
        vendor.corsid = original_corsid
        vendor.last_date_of_site_visit = request.POST.get('last_date_of_site_visit') or vendor.last_date_of_site_visit
        vendor.date_of_installation = request.POST.get('date_of_installation') or vendor.date_of_installation
        vendor.date_of_monumentation = request.POST.get('date_of_monumentation') or vendor.date_of_monumentation
        vendor.station_status = request.POST.get('status_of_station')
        vendor.dimension_of_pillar = request.POST.get('dimension_of_pillar')
        vendor.height_of_bottom_of_antenna_from_base_of_pillar = request.POST.get('height_of_bottom_of_antenna_from_base_of_pillar')
        vendor.height_of_bottom_of_antenna_from_top_of_base_plate = request.POST.get('height_of_bottom_of_antenna_from_top_of_base_plate')
        vendor.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom = request.POST.get('height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom')
        vendor.dimension_of_pedestal = request.POST.get('dimension_of_pedestal')
        vendor.electricity_provider = request.POST.get('electricity_provider')
        vendor.electricity_meter_no = request.POST.get('electricity_meter_no')
        vendor.twonumber_of_solar_panels = request.POST.get('twonumber_of_solar_panels')
        vendor.capacity_of_solar_panel = request.POST.get('capacity_of_solar_panel')
        vendor.serial_no_of_solar_panels1and2 = request.POST.get('serial_no_of_solar_panels1and2')
        vendor.batteries_12v_2 = request.POST.get('batteries_12v_2')
        vendor.company_name_and_no_of_batteries = request.POST.get('company_name_and_no_of_batteries')
        vendor.company_name_of_sim1 = request.POST.get('company_name_of_sim1')
        vendor.sim1_plan_validity_and_sim1_no = request.POST.get('sim1_plan_validity_and_sim1_no')
        vendor.company_name_of_sim2 = request.POST.get('company_name_of_sim2')
        vendor.sim2_plan_validity_and_sim2_no = request.POST.get('sim2_plan_validity_and_sim2_no')
        vendor.company_name_and_no_of_broadband = request.POST.get('company_name_and_no_of_broadband')
        vendor.broadband_plan_validity = request.POST.get('broadband_plan_validity')
        vendor.antenna_type_and_serial_no = request.POST.get('antenna_type_and_serial_no')
        vendor.date_of_installation_of_antenna = request.POST.get('date_of_installation_of_antenna') or vendor.date_of_installation_of_antenna
        vendor.receiver_model_name_and_serial_no = request.POST.get('receiver_model_name_and_serial_no')
        vendor.date_of_installation_of_receiver_and_firmware = request.POST.get('date_of_installation_of_receiver_and_firmware') or vendor.date_of_installation_of_receiver_and_firmware
        vendor.date_of_installation_of_radome_and_serial_no = request.POST.get('date_of_installation_of_radome_and_serial_no') or vendor.date_of_installation_of_radome_and_serial_no
        vendor.serial_no_of_meteorological_sensor = request.POST.get('serial_no_of_meteorological_sensor')
        vendor.date_of_installation_of_meteorological_sensor = request.POST.get('date_of_installation_of_meteorological_sensor') or vendor.date_of_installation_of_meteorological_sensor
        vendor.meteorological_sensor_type_and_firmware = request.POST.get('meteorological_sensor_type_and_firmware')
        gnss_data_frequencies = request.POST.getlist('gnss_data_frequencies')
        vendor.gnss_data_frequencies = ','.join(gnss_data_frequencies) or vendor.gnss_data_frequencies
        vendor.vendor_time = date
        vendor.operationmaintainanceremark = request.POST.get('operationmaintainanceremark')

        # Handle image uploads and renaming
        if request.FILES.get('image_east'):
            image_east = request.FILES['image_east']
            new_filename = rename_image(image_east.name, vendor.corsid, date, 'east')
            vendor.image_east.save(new_filename, image_east, save=False)
        if request.FILES.get('image_west'):
            image_west = request.FILES['image_west']
            new_filename = rename_image(image_west.name, vendor.corsid, date, 'west')
            vendor.image_west.save(new_filename, image_west, save=False)
        if request.FILES.get('image_north'):
            image_north = request.FILES['image_north']
            new_filename = rename_image(image_north.name, vendor.corsid, date, 'north')
            vendor.image_north.save(new_filename, image_north, save=False)
        if request.FILES.get('image_south'):
            image_south = request.FILES['image_south']
            new_filename = rename_image(image_south.name, vendor.corsid, date, 'south')
            vendor.image_south.save(new_filename, image_south, save=False)

        # Handle additional form logic
        install_sensor = request.POST.get('serial_no_of_meteorological_sensor')
        additional_info = request.POST.get('additional_info')
        if 'serial_no_of_meteorological_sensor' in request.POST:
            if install_sensor == 'yes' and additional_info:
                vendor.serial_no_of_meteorological_sensor = additional_info
            elif install_sensor == 'None':
                vendor.serial_no_of_meteorological_sensor = 'Not Install'
        else:
            vendor.serial_no_of_meteorological_sensor = vendor.serial_no_of_meteorological_sensor

        install_logging = request.POST.get('logging_interval_of_gnss_data')
        additional_data = request.POST.get('additional_loginig')
        if 'logging_interval_of_gnss_data' in request.POST:
            if install_logging == 'logging' and additional_data:
                vendor.logging_interval_of_gnss_data = additional_data
            elif install_logging == 'YES':
                vendor.logging_interval_of_gnss_data = 'YES'
        else:
            vendor.logging_interval_of_gnss_data = vendor.logging_interval_of_gnss_data

        vendor.save()
        messages.success(request, 'Successfully updated your data')
        return redirect('/vender_dashboard')

    return render(request, 'edit_vendordata.html', {'vendor': vendor})




def corsadmin_login(request):
    error_message = None  # Initialize error message
    if request.method == "POST":
        username = request.POST.get('role')
        password = request.POST.get('password')
        user = authenticate(username=username, password=password)
        
        if user is not None:
            login(request, user)
            request.session['user_id'] = user.id
            
            if username == 'admin':
                return redirect('corsadmin_dashboard')
            elif username == 'OC_SGW':
                user.OC_SGW = True
                return redirect('oc_sgw_dashboard')
            elif username == 'asggrfandgded':
                user.OC_SGW = True
                return redirect('showdata_asg')
        else:
            error_message = "Invalid username or password. Please try again."

    return render(request, 'admin_login.html', {'error_message': error_message})


@login_required(login_url='corsadmin_login')
def corsadmin_dashboard(request):
    query = request.POST.get('searchdata','')
    selected_gdc = request.POST.get('gdc_user', '')  # Get selected GD user
    selected_state = request.POST.get('state', '')   # Get selected state
    request.session['selected_state'] = selected_state
    gd_userss = User.objects.filter(gdc=True).order_by('username')
    request.session['query'] = query
    data = CorsAppCentreData.objects.all()    
    if selected_gdc:
        data = data.filter(gdc_username=selected_gdc)
    if selected_state:
        data = data.filter(state=selected_state)
   
    states = CorsAppCentreData.objects.values_list('state', flat=True).distinct().order_by('state')
    if query:
        data = data.filter(Q(state__icontains=query)|Q(corsid__icontains=query) |Q(site_name__icontains=query) |Q(site_code__icontains=query) |Q(vendor_username__icontains=query) |Q(gdc_username__icontains=query))
    
        
    context = {
        'data': data,
        'gd_userss': gd_userss,
        'states': states,  # Pass states list to the template
        'selected_gdc': selected_gdc,
        'selected_state': selected_state

    }
    return render(request,'admin_dashboard.html',context)


def get_states_for_cors(request):
    gdc_user = request.GET.get('gdc_user')
    if gdc_user:
        states = CorsAppCentreData.objects.filter(gdc_username=gdc_user).values_list('state', flat=True).distinct()
        options = '<option value="">Select State</option>'
        for state in states:
            options += f'<option value="{state}">{state}</option>'
        return JsonResponse(options, safe=False)
    return JsonResponse('<option value="">Select State</option>', safe=False)

# @login_required(login_url='/')
# def oc_sgw_dashboard(request):
#     query = request.POST.get('query')
#     request.session['query'] = query
#     data =CorsAppGdcData.objects.all()
#     if query:
#         data = data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
    
#     return render(request, 'oc_sgw_dashboard.html',{'data':data})

@login_required(login_url='/')
def oc_sgw_dashboard(request):
    query = request.POST.get('query') or request.GET.get('query') or request.session.get('query')
    
    if query:
        request.session['query'] = query
    else:
        request.session['query'] = None  # clear stale search on fresh load

    data = CorsAppGdcData.objects.all()

    if query:
        data = data.filter(
            Q(corsid__icontains=query) |
            Q(site_name__icontains=query) |
            Q(state_name__icontains=query) |
            Q(dist_name__icontains=query) |
            Q(tahsil_name__icontains=query) |
            Q(address__icontains=query) |
            Q(pin_code__icontains=query) |
            Q(person_of_gdc__icontains=query) |
            Q(remark__icontains=query) |
            Q(dir_remark__icontains=query) |
            Q(gnrb_remark__icontains=query) |
            Q(gd_director_name__icontains=query) |
            Q(director_verify_status__icontains=query) |
            Q(status__icontains=query)
        )

    return render(request, 'oc_sgw_dashboard.html', {'data': data, 'query': query})


@csrf_exempt
def oc_sgw_dashboard_update_status(request):
    if request.method != 'POST':
        return JsonResponse(
            {'status': 'error', 'message': 'Only POST method allowed'},
            status=405
        )

    try:
        gdcid = request.POST.get('gdcid')
        new_status = request.POST.get('status')
        gnrb_remark = request.POST.get('gnrb_remark', '').strip()   # optional

        if not gdcid or not new_status:
            return JsonResponse(
                {'status': 'error', 'message': 'Missing gdcid or status'},
                status=400
            )

        obj = CorsAppGdcData.objects.get(gdcid=gdcid)

        # Update status
        obj.status = new_status

        # If it's a Return action and remark is provided → save it
        if new_status == 'Return' and gnrb_remark:
            obj.gnrb_remark = gnrb_remark

        obj.save()

        return JsonResponse({
            'status': 'success',
            'message': f'Status updated to {new_status}',
            'new_status': new_status,
            'remark_saved': bool(gnrb_remark and new_status == 'Return')
        })

    except CorsAppGdcData.DoesNotExist:
        return JsonResponse(
            {'status': 'error', 'message': f'Record with gdcid={gdcid} not found'},
            status=404
        )
    except Exception as e:
        return JsonResponse(
            {'status': 'error', 'message': str(e)},
            status=500
        )

@login_required(login_url='/')
def oc_sgw_dashboard_gdcedit(request,corsid):
    date = datetime.now()
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username
    gdc_data = get_object_or_404(CorsAppGdcData, corsid=corsid)
    gdc_username_entry = CorsAppCentreData.objects.filter(corsid=corsid).first()
    gdc_username = gdc_username_entry.gdc_username if gdc_username_entry else None
    if request.method =='POST':
        gdc_data.dist_name = request.POST.get('dist_name')
        gdc_data.tahsil_name = request.POST.get('tahsil_name')
        gdc_data.address = request.POST.get('address')
        gdc_data.pin_code = request.POST.get('pin_code')
        gdc_data.gdc_name = gdc_username
        gdc_data.corson = request.POST.get('corson') or gdc_data.corson
        gdc_data.verticality_of_antenna = request.POST.get('verticality_of_antenna') or gdc_data.verticality_of_antenna
        gdc_data.person_of_gdc = request.POST.get('person_of_gdc')
        gdc_data.contact_no_of_gdc = request.POST.get('contact_no_of_gdc')
        gdc_data.last_date_of_gdc_visit = request.POST.get('last_date_of_gdc_visit')
        gdc_data.remark = request.POST.get('remark')
        gdc_data.lastupdateby = username
        gdc_data.updatetime = date
        if request.FILES.get('closeup_image'):
            closeup_image = request.FILES['closeup_image']
            new_filename = rename_image(closeup_image.name, gdc_data.corsid, date, 'closeup_image')
            gdc_data.closeup_image.save(new_filename, closeup_image, save=False)
        if request.FILES.get('image_east'):
            image_east = request.FILES['image_east']
            new_filename = rename_image(image_east.name, gdc_data.corsid, date, 'east')
            gdc_data.image_east.save(new_filename, image_east, save=False)
        if request.FILES.get('image_west'):
            image_west = request.FILES['image_west']
            new_filename = rename_image(image_west.name, gdc_data.corsid, date, 'west')
            gdc_data.image_west.save(new_filename, image_west, save=False)
        if request.FILES.get('image_north'):
            image_north = request.FILES['image_north']
            new_filename = rename_image(image_north.name, gdc_data.corsid, date, 'north')
            gdc_data.image_north.save(new_filename, image_north, save=False)
        if request.FILES.get('image_south'):
            image_south = request.FILES['image_south']
            new_filename = rename_image(image_south.name, gdc_data.corsid, date, 'south')
            gdc_data.image_south.save(new_filename, image_south, save=False)
        gdc_data.save()
        messages.success(request, 'Successfully updated your data')
        return redirect('oc_sgw_dashboard')
    return render(request,'oc_sgw_dashboard_gdcedit.html',{'gdc_data':gdc_data})


@login_required(login_url='/')
def sgw_gdc_datalog(request):
    if request.method =='POST':
        corsid = request.POST['corsid']
        startdate = request.POST.get('startdate')
        enddate = request.POST.get('enddate')
        request.session['corsid'] = corsid
        request.session['startdate'] = startdate
        request.session['enddate'] = enddate
        
        if corsid:
           gdc_data  = CorsAppGdcDataBackup.objects.filter(corsid=corsid)
        else:    
           gdc_data  = CorsAppGdcDataBackup.objects.filter(updatetime__range=[startdate, enddate])

        context = {
            'gdc_data':gdc_data
        }
        return render(request,'sgw_gdc_datalog.html',context)
    return render(request,'sgw_gdc_datalog.html')  


@login_required(login_url='/')


# def sgw_gdc_download_csv(request):
#     query = request.session.get('query')
#     selected_state = request.session.get('selected_state')

#     gdc_data = CorsAppGdcData.objects.all()

#     if query:
#         gdc_data = gdc_data.filter(
#             Q(corsid__icontains=query) |
#             Q(site_name__icontains=query) |
#             Q(state_name__icontains=query)
#         )
#     elif selected_state:
#         gdc_data = gdc_data.filter(state_name=selected_state)

#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'

#     writer = csv.writer(response)

#     # CSV Header
#     writer.writerow([
#         'GDC ID',
#         'Site Code',
#         'CORS ID',
#         'Site Name',
#         'State Name',
#         'District Name',
#         'Tahsil Name',
#         'Address',
#         'Cors On',
#         'Verticality of Antenna',
#         'PIN Code',
#         'GDC Name',
#         'Authorised Person Name',
#         'Authorised Person Contact No',
#         'Last Date of GDC Visit',
#         'Inspection Remark',
#         'Image East',
#         'Image West',
#         'Image North',
#         'Image South',
#         'Closeup Image',
#         'User ID',
#         'Status',
#         'Update Time',
#         'Last Update By',
#         'GD Director Name',
#         'Director Verify Status',
#         'Director Remark',
#         'GNRB Remark'
#     ])

#     for data in gdc_data:
#         writer.writerow([
#             data.gdcid,
#             data.site_code,
#             data.corsid,
#             data.site_name,
#             data.state_name,
#             data.dist_name,
#             data.tahsil_name,
#             data.address,
#             data.corson,
#             data.verticality_of_antenna,
#             data.pin_code,
#             data.gdc_name,
#             data.person_of_gdc,
#             data.contact_no_of_gdc,
#             data.last_date_of_gdc_visit,
#             data.remark,
#             data.image_east.url if data.image_east else 'No Image',
#             data.image_west.url if data.image_west else 'No Image',
#             data.image_north.url if data.image_north else 'No Image',
#             data.image_south.url if data.image_south else 'No Image',
#             data.closeup_image.url if data.closeup_image else 'No Image',
#             data.id,
#             data.status,
#             data.updatetime,
#             data.lastupdateby,
#             data.gd_director_name,
#             data.director_verify_status,
#             data.dir_remark,
#             data.gnrb_remark
#         ])

#     return response     


@login_required(login_url='/')
def oc_sgw_dashboard_vendor(request):
    query = request.POST.get('query')
    request.session['query'] = query
    data =CorsAppVendorData.objects.all()
    if query:
        data = data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
    return render(request, 'oc_sgw_dashboard_vendor.html',{'data':data})  

@csrf_exempt
def oc_sgw_dashboard_vendorupdate_status(request):
    if request.method == 'POST':
        try:
            id = request.POST.get('vendorid')
            status = request.POST.get('status')
            obj = CorsAppVendorData.objects.get(vendorid=id)
            obj.status = status
            obj.save()
            return JsonResponse({'status': 'success'})
        except CorsAppVendorData.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Object does not exist'}, status=400)
    return JsonResponse({'status': 'error', 'message': 'Invalid request method'}, status=400) 


@login_required(login_url='/')
def sgw_vendor_datalog(request):
    corsid = request.POST.get('corsid')
    startdate = request.POST.get('startdate')
    enddate = request.POST.get('enddate')
    request.session['corsid'] = corsid
    request.session['startdate'] = startdate
    request.session['enddate'] = enddate
    if corsid:
        data  = CorsAppVendorDataBackup.objects.filter(corsid=corsid)
    else:    
        data  = CorsAppVendorDataBackup.objects.filter(vendor_time__range=[startdate, enddate])
    
    
    context = {
        'datasss':data
    }
    return render(request,'sgw_vendor_datalog.html',context)


# @login_required(login_url='/')
# def sgw_vendor_download_csv(request):
#     query = request.session.get('query')
#     vendor_data = CorsAppVendorData.objects.all()
#     if query:
#         vendor_data = vendor_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="vendor_data.csv"'

#     writer = csv.writer(response)
 
#     writer.writerow([
#         'CORS ID', 'Site Name', 'State', 'Date of Monumentation', 'Date of Installation', 'Station Status', 
#         'Antenna Type and Serial No.', 'Date of Installation of Antenna', 'Offset Parameter of Antenna', 
#         'Height of Bottom of Antenna from Base of Pillar (cm)', 'Height of Bottom of Antenna from Top of Base Plate (cm)', 
#         'Height of Bottom of Antenna from Solar Panel Lower Angle Bottom (cm)', 'Dimension of Pillar (H*W*B) in cm', 
#         'Dimension of Pedestal (H*W*B) in cm', 'GNSS Data Logging Interval is 1 second', 'GNSS Data Frequencies', 
#         'Electricity Provider Name & Connection No', 'Two No. of Solar Panels (60 W)', 'Serial No. of Solar Panel 1 and 2', 
#         '2 No. of Batteries (12V) (DC)', 'Company Name and Serial No. of Batteries', 'Company Name of SIM1 & Mobile No.', 
#         'Company Name of SIM2 & Mobile No.', 'Company Name and Serial No. of Broadband', 'Broadband Plan Validity', 
#         'Receiver Model name and Serial No.', 'Date of Installation of Receiver and Firmware', 
#         'Date of Installation of Radome and Serial No', 'Serial No. of Meteorological Sensor if any', 
#         'Date of Installation of Meteorological Sensor', 'Meteorological Sensor Type and Firmware', 
#         'Last Date of Site Visit', 'Operation & Maintenance Remark', 'Image East', 'Image West', 'Image North', 
#         'Image South','Status'
#     ])


#     for data in vendor_data:
#         writer.writerow([
#             data.corsid, data.site_name, data.state_name, data.date_of_monumentation, data.date_of_installation, 
#             data.station_status, data.antenna_type_and_serial_no, data.date_of_installation_of_antenna, 
#             data.offset_parameter_of_antenna.url if data.offset_parameter_of_antenna else 'No File Available', 
#             data.height_of_bottom_of_antenna_from_base_of_pillar, data.height_of_bottom_of_antenna_from_top_of_base_plate, 
#             data.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom, data.dimension_of_pillar, 
#             data.dimension_of_pedestal, data.logging_interval_of_gnss_data, data.gnss_data_frequencies, 
#             data.electricity_provider, data.twonumber_of_solar_panels, data.serial_no_of_solar_panels1and2, 
#             data.batteries_12v_2, data.company_name_and_no_of_batteries, data.company_name_of_sim1, 
#             data.company_name_of_sim2, 
#             data.company_name_and_no_of_broadband, data.broadband_plan_validity, data.receiver_model_name_and_serial_no, 
#             data.date_of_installation_of_receiver_and_firmware, data.date_of_installation_of_radome_and_serial_no, 
#             data.serial_no_of_meteorological_sensor, data.date_of_installation_of_meteorological_sensor, 
#             data.meteorological_sensor_type_and_firmware, data.last_date_of_site_visit, 
#             data.operationmaintainanceremark, data.image_east.url if data.image_east else 'No Image Available', 
#             data.image_west.url if data.image_west else 'No Image Available', 
#             data.image_north.url if data.image_north else 'No Image Available', 
#             data.image_south.url if data.image_south else 'No Image Available',
#             data.status
#         ])

#     return response    

@login_required(login_url='/')
def edit_oc_sgw_dashboard_vendor(request, corsid):
    date = datetime.now()
    vendor = get_object_or_404(CorsAppVendorData, corsid=corsid)
    original_corsid = vendor.corsid

    if request.method == 'POST':
        vendor.corsid = original_corsid
        vendor.last_date_of_site_visit = request.POST.get('last_date_of_site_visit') or vendor.last_date_of_site_visit
        vendor.date_of_installation = request.POST.get('date_of_installation') or vendor.date_of_installation
        vendor.date_of_monumentation = request.POST.get('date_of_monumentation') or vendor.date_of_monumentation
        vendor.station_status = request.POST.get('status_of_station')
        vendor.dimension_of_pillar = request.POST.get('dimension_of_pillar')
        vendor.height_of_bottom_of_antenna_from_base_of_pillar = request.POST.get('height_of_bottom_of_antenna_from_base_of_pillar')
        vendor.height_of_bottom_of_antenna_from_top_of_base_plate = request.POST.get('height_of_bottom_of_antenna_from_top_of_base_plate')
        vendor.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom = request.POST.get('height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom')
        vendor.dimension_of_pedestal = request.POST.get('dimension_of_pedestal')
        vendor.electricity_provider = request.POST.get('electricity_provider')
        vendor.electricity_meter_no = request.POST.get('electricity_meter_no')
        vendor.twonumber_of_solar_panels = request.POST.get('twonumber_of_solar_panels')
        vendor.capacity_of_solar_panel = request.POST.get('capacity_of_solar_panel')
        vendor.serial_no_of_solar_panels1and2 = request.POST.get('serial_no_of_solar_panels1and2')
        vendor.batteries_12v_2 = request.POST.get('batteries_12v_2')
        vendor.company_name_and_no_of_batteries = request.POST.get('company_name_and_no_of_batteries')
        vendor.company_name_of_sim1 = request.POST.get('company_name_of_sim1')
        vendor.sim1_plan_validity_and_sim1_no = request.POST.get('sim1_plan_validity_and_sim1_no')
        vendor.company_name_of_sim2 = request.POST.get('company_name_of_sim2')
        vendor.sim2_plan_validity_and_sim2_no = request.POST.get('sim2_plan_validity_and_sim2_no')
        vendor.company_name_and_no_of_broadband = request.POST.get('company_name_and_no_of_broadband')
        vendor.broadband_plan_validity = request.POST.get('broadband_plan_validity')
        vendor.antenna_type_and_serial_no = request.POST.get('antenna_type_and_serial_no')
        vendor.date_of_installation_of_antenna = request.POST.get('date_of_installation_of_antenna') or vendor.date_of_installation_of_antenna
        vendor.receiver_model_name_and_serial_no = request.POST.get('receiver_model_name_and_serial_no')
        vendor.date_of_installation_of_receiver_and_firmware = request.POST.get('date_of_installation_of_receiver_and_firmware') or vendor.date_of_installation_of_receiver_and_firmware
        vendor.date_of_installation_of_radome_and_serial_no = request.POST.get('date_of_installation_of_radome_and_serial_no') or vendor.date_of_installation_of_radome_and_serial_no
        vendor.serial_no_of_meteorological_sensor = request.POST.get('serial_no_of_meteorological_sensor')
        vendor.date_of_installation_of_meteorological_sensor = request.POST.get('date_of_installation_of_meteorological_sensor') or vendor.date_of_installation_of_meteorological_sensor
        vendor.meteorological_sensor_type_and_firmware = request.POST.get('meteorological_sensor_type_and_firmware')
        gnss_data_frequencies = request.POST.getlist('gnss_data_frequencies')
        vendor.gnss_data_frequencies = ','.join(gnss_data_frequencies) or vendor.gnss_data_frequencies
        vendor.vendor_time = date
        vendor.operationmaintainanceremark = request.POST.get('operationmaintainanceremark')

        # Handle image uploads and renaming
        if request.FILES.get('image_east'):
            image_east = request.FILES['image_east']
            new_filename = rename_image(image_east.name, vendor.corsid, date, 'east')
            vendor.image_east.save(new_filename, image_east, save=False)
        if request.FILES.get('image_west'):
            image_west = request.FILES['image_west']
            new_filename = rename_image(image_west.name, vendor.corsid, date, 'west')
            vendor.image_west.save(new_filename, image_west, save=False)
        if request.FILES.get('image_north'):
            image_north = request.FILES['image_north']
            new_filename = rename_image(image_north.name, vendor.corsid, date, 'north')
            vendor.image_north.save(new_filename, image_north, save=False)
        if request.FILES.get('image_south'):
            image_south = request.FILES['image_south']
            new_filename = rename_image(image_south.name, vendor.corsid, date, 'south')
            vendor.image_south.save(new_filename, image_south, save=False)

        # Handle additional form logic
        install_sensor = request.POST.get('serial_no_of_meteorological_sensor')
        additional_info = request.POST.get('additional_info')
        if 'serial_no_of_meteorological_sensor' in request.POST:
            if install_sensor == 'yes' and additional_info:
                vendor.serial_no_of_meteorological_sensor = additional_info
            elif install_sensor == 'None':
                vendor.serial_no_of_meteorological_sensor = 'Not Install'
        else:
            vendor.serial_no_of_meteorological_sensor = vendor.serial_no_of_meteorological_sensor

        install_logging = request.POST.get('logging_interval_of_gnss_data')
        additional_data = request.POST.get('additional_loginig')
        if 'logging_interval_of_gnss_data' in request.POST:
            if install_logging == 'logging' and additional_data:
                vendor.logging_interval_of_gnss_data = additional_data
            elif install_logging == 'YES':
                vendor.logging_interval_of_gnss_data = 'YES'
        else:
            vendor.logging_interval_of_gnss_data = vendor.logging_interval_of_gnss_data

        vendor.save()
        messages.success(request, 'Successfully updated your data')
        return redirect('/oc_sgw_dashboard_vendor')

    return render(request, 'edit_oc_sgw_dashboard_vendor.html', {'vendor': vendor})


@csrf_exempt
def oc_sgw_dashboard_corsupdate_status(request):
    if request.method == 'POST':
        try:
            id = request.POST.get('id')
            status = request.POST.get('status')
            obj = CorsAppCentreData.objects.get(id=id)
            obj.status = status
            obj.save()
            return JsonResponse({'status': 'success'})
        except CorsAppCentreData.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Object does not exist'}, status=400)
    return JsonResponse({'status': 'error', 'message': 'Invalid request method'}, status=400) 


@login_required(login_url='/')
def edit_oc_sgw_dashboard_cors(request, corsid):
    date = datetime.now()
    username_vendor = User.objects.filter(vendor=1)
    username_gdc = User.objects.filter(gdc=1)
    controlcentre = CorsAppCentreData.objects.get(corsid=corsid)
    if request.method == 'POST':
        controlcentre.coordinates_of_sites_dms_lat = request.POST.get('coordinates_of_sites_dms_lat')
        controlcentre.coordinates_of_sites_dms_long = request.POST.get('coordinates_of_sites_dms_long')
        controlcentre.coordinates_of_sites_dms_elp_height = request.POST.get('coordinates_of_sites_dms_elp_height')
        controlcentre.vendor_username = request.POST.get('vendor_username')
        controlcentre.gdc_username = request.POST.get('gdc_username')
        controlcentre.updatetime=date
        controlcentre.save()
        messages.success(request, 'Successfully updated your data')
        return redirect('oc_sgw_dashboard_cors')
    return render(request, 'edit_oc_sgw_dashboard_cors.html', {'controlcentre': controlcentre, 'username_vendor': username_vendor, 'username_gdc': username_gdc})

@login_required(login_url='/')
def oc_sgw_dashboard_cors(request):
    query = request.POST.get('query')
    request.session['query'] = query
    data =CorsAppCentreData.objects.all()
    if query:
        data = data.filter(
            Q(state__icontains=query) |
            Q(corsid__icontains=query) |
            Q(site_name__icontains=query) |
            Q(site_code__icontains=query) |
            Q(vendor_username__icontains=query) |
            Q(gdc_username__icontains=query)
        )
    
    return render(request, 'oc_sgw_dashboard_cors.html',{'data':data})


def sgw_cors_datalog(request):
    corsid = request.POST.get('corsid')
    startdate = request.POST.get('startdate')
    enddate = request.POST.get('enddate')
    request.session['corsid'] = corsid
    request.session['startdate'] = startdate
    request.session['enddate'] = enddate
    if corsid:
        data  = CorsAppCentreDataBackup.objects.filter(corsid=corsid)
    else:    
        data  = CorsAppCentreDataBackup.objects.filter(updatetime__range=[startdate, enddate])
        
    context = {
        'data':data 
    }
    return render(request,'sgw_cors_datalog.html',context)

# @login_required(login_url='/')
# def sgw_cors_download_csv(request):
#     query = request.session.get('query')
#     selected_state = request.session.get('selected_state')
    
#     if query:
#         data = CorsAppCentreData.objects.filter(
#             Q(state__icontains=query) |
#             Q(corsid__icontains=query) |
#             Q(site_name__icontains=query) |
#             Q(site_code__icontains=query) |
#             Q(vendor_username__icontains=query) |
#             Q(gdc_username__icontains=query)
#         )
#     elif selected_state:
#         data = CorsAppCentreData.objects.filter(state=selected_state)    
#     else:
#         data = CorsAppCentreData.objects.all()

#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="cors_data.csv"'

#     writer = csv.writer(response)
#     writer.writerow(['CorsID', 'State', 'Site Name', 'Site Code', 'Latitude of Site (DMS)', 'Longitude of Site (DMS)', 'Ellipsoid Height (m)', 'Vendor Username', 'GDC Username','Status'])

#     for item in data:
        
#         writer.writerow([item.corsid, item.state, item.site_name, item.site_code, item.coordinates_of_sites_dms_lat, item.coordinates_of_sites_dms_long, item.coordinates_of_sites_dms_elp_height, item.vendor_username, item.gdc_username,item.status])

#     return response

@login_required(login_url='/')
def vandor_admindashboard(request):
    query = request.POST.get('searchdata','')
    selected_gdc = request.POST.get('gdc_user', '')  # Get selected GD user
    selected_state = request.POST.get('state', '')   # Get selected state
    request.session['selected_state'] = selected_state
    request.session['search_query'] = query  # ✅ Add this line
    # gd_userss = User.objects.filter(gdc=True)
    states = CorsAppVendorData.objects.values_list('state_name', flat=True).distinct().order_by('state_name')
    data = CorsAppVendorData.objects.all()
    # if selected_gdc:
    #     data = data.filter(gdc_username=selected_gdc)
    if selected_state:
        data = data.filter(state_name=selected_state)
    if query:
        data = data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
    context = {
        'data': data,
        # 'gd_userss': gd_userss,
        'states': states,  # Pass states list to the template
        'selected_gdc': selected_gdc,
        'selected_state': selected_state

    }
    return render(request,'vandor_admindashboard.html',context)


# def download_vendor_data_csv(request):
#     selected_state = request.session.get('selected_state')  # Get state from session

#     # Create the HTTP response
#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="cors_app_vendor_data.csv"'

#     writer = csv.writer(response)

#     # Write header row
#     writer.writerow([
#         'vendorid', 'corsid', 'state_name', 'site_name', 'last_date_of_site_visit',
#         'date_of_installation', 'date_of_monumentation', 'station_status', 'dimension_of_pillar',
#         'height_of_bottom_of_antenna_from_base_of_pillar', 'height_of_bottom_of_antenna_from_top_of_base_plate',
#         'height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom', 'dimension_of_pedestal',
#         'electricity_provider', 'electricity_meter_no', 'twonumber_of_solar_panels', 'capacity_of_solar_panel',
#         'serial_no_of_solar_panels1and2', 'batteries_12v_2', 'company_name_and_no_of_batteries',
#         'company_name_of_sim1', 'sim1_plan_validity_and_sim1_no', 'company_name_of_sim2', 'sim2_plan_validity_and_sim2_no',
#         'company_name_and_no_of_broadband', 'broadband_plan_validity', 'antenna_type_and_serial_no',
#         'date_of_installation_of_antenna', 'receiver_model_name_and_serial_no', 'date_of_installation_of_receiver_and_firmware',
#         'date_of_installation_of_radome_and_serial_no', 'serial_no_of_meteorological_sensor',
#         'date_of_installation_of_meteorological_sensor', 'meteorological_sensor_type_and_firmware',
#         'logging_interval_of_gnss_data', 'gnss_data_frequencies', 'vendor_time', 'operationmaintainanceremark',
#         'status', 'id'
#     ])

#     # Apply filter if selected_state exists
#     queryset = CorsAppVendorData.objects.all()
#     if selected_state:
#         queryset = queryset.filter(state_name=selected_state)

#     # Write data rows
#     for obj in queryset:
#         writer.writerow([
#             obj.vendorid, obj.corsid, obj.state_name, obj.site_name, obj.last_date_of_site_visit,
#             obj.date_of_installation, obj.date_of_monumentation, obj.station_status, obj.dimension_of_pillar,
#             obj.height_of_bottom_of_antenna_from_base_of_pillar, obj.height_of_bottom_of_antenna_from_top_of_base_plate,
#             obj.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom, obj.dimension_of_pedestal,
#             obj.electricity_provider, obj.electricity_meter_no, obj.twonumber_of_solar_panels, obj.capacity_of_solar_panel,
#             obj.serial_no_of_solar_panels1and2, obj.batteries_12v_2, obj.company_name_and_no_of_batteries,
#             obj.company_name_of_sim1, obj.sim1_plan_validity_and_sim1_no, obj.company_name_of_sim2, obj.sim2_plan_validity_and_sim2_no,
#             obj.company_name_and_no_of_broadband, obj.broadband_plan_validity, obj.antenna_type_and_serial_no,
#             obj.date_of_installation_of_antenna, obj.receiver_model_name_and_serial_no, obj.date_of_installation_of_receiver_and_firmware,
#             obj.date_of_installation_of_radome_and_serial_no, obj.serial_no_of_meteorological_sensor,
#             obj.date_of_installation_of_meteorological_sensor, obj.meteorological_sensor_type_and_firmware,
#             obj.logging_interval_of_gnss_data, obj.gnss_data_frequencies, obj.vendor_time, obj.operationmaintainanceremark,
#             obj.status, obj.id
#         ])

#     return response

# def download_vendor_data_csv(request):
#     # ✅ Read both filters from GET params
#     selected_state = request.GET.get('state', '').strip()
#     search_query = request.GET.get('search', '').strip()

def download_vendor_data_csv(request):
    # ✅ Read from GET params first, fall back to session
    selected_state = request.GET.get('state', '').strip() or request.session.get('selected_state', '')
    search_query = request.GET.get('search', '').strip() or request.session.get('search_query', '')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="cors_app_vendor_data.csv"'
    writer = csv.writer(response)

    writer.writerow([
        'vendorid', 'corsid', 'state_name', 'site_name', 'last_date_of_site_visit',
        'date_of_installation', 'date_of_monumentation', 'station_status', 'dimension_of_pillar',
        'height_of_bottom_of_antenna_from_base_of_pillar', 'height_of_bottom_of_antenna_from_top_of_base_plate',
        'height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom', 'dimension_of_pedestal',
        'electricity_provider', 'electricity_meter_no', 'twonumber_of_solar_panels', 'capacity_of_solar_panel',
        'serial_no_of_solar_panels1and2', 'batteries_12v_2', 'company_name_and_no_of_batteries',
        'company_name_of_sim1', 'sim1_plan_validity_and_sim1_no', 'company_name_of_sim2', 'sim2_plan_validity_and_sim2_no',
        'company_name_and_no_of_broadband', 'broadband_plan_validity', 'antenna_type_and_serial_no',
        'date_of_installation_of_antenna', 'receiver_model_name_and_serial_no', 'date_of_installation_of_receiver_and_firmware',
        'date_of_installation_of_radome_and_serial_no', 'serial_no_of_meteorological_sensor',
        'date_of_installation_of_meteorological_sensor', 'meteorological_sensor_type_and_firmware',
        'logging_interval_of_gnss_data', 'gnss_data_frequencies', 'vendor_time', 'operationmaintainanceremark',
        'status', 'id'
    ])

    queryset = CorsAppVendorData.objects.all()

    # ✅ Apply state filter (same as dashboard)
    if selected_state:
        queryset = queryset.filter(state_name=selected_state)

    # ✅ Apply search filter (same as dashboard)
    if search_query:
        queryset = queryset.filter(
            Q(corsid__icontains=search_query) |
            Q(site_name__icontains=search_query) |
            Q(state_name__icontains=search_query)
        )

    for obj in queryset:
        writer.writerow([
            obj.vendorid, obj.corsid, obj.state_name, obj.site_name, obj.last_date_of_site_visit,
            obj.date_of_installation, obj.date_of_monumentation, obj.station_status, obj.dimension_of_pillar,
            obj.height_of_bottom_of_antenna_from_base_of_pillar, obj.height_of_bottom_of_antenna_from_top_of_base_plate,
            obj.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom, obj.dimension_of_pedestal,
            obj.electricity_provider, obj.electricity_meter_no, obj.twonumber_of_solar_panels, obj.capacity_of_solar_panel,
            obj.serial_no_of_solar_panels1and2, obj.batteries_12v_2, obj.company_name_and_no_of_batteries,
            obj.company_name_of_sim1, obj.sim1_plan_validity_and_sim1_no, obj.company_name_of_sim2, obj.sim2_plan_validity_and_sim2_no,
            obj.company_name_and_no_of_broadband, obj.broadband_plan_validity, obj.antenna_type_and_serial_no,
            obj.date_of_installation_of_antenna, obj.receiver_model_name_and_serial_no, obj.date_of_installation_of_receiver_and_firmware,
            obj.date_of_installation_of_radome_and_serial_no, obj.serial_no_of_meteorological_sensor,
            obj.date_of_installation_of_meteorological_sensor, obj.meteorological_sensor_type_and_firmware,
            obj.logging_interval_of_gnss_data, obj.gnss_data_frequencies, obj.vendor_time, obj.operationmaintainanceremark,
            obj.status, obj.id
        ])

    return response


# @login_required(login_url='/')
# def gdc_admindashboard(request):
#     query = request.POST.get('searchdata','')
#     # selected_gdc = request.POST.get('gdc_user', '')  # Get selected GD user
#     selected_state = request.POST.get('state', '')   # Get selected state
#     request.session['selected_state'] = selected_state
#     # gd_userss = User.objects.filter(gdc=True)
#     states = CorsAppGdcData.objects.values_list('state_name', flat=True).distinct().order_by('state_name')
#     data = CorsAppGdcData.objects.all()
#     # if selected_gdc:
#     #     data = data.filter(gdc_username=selected_gdc)
#     if selected_state:
#         data = data.filter(state_name=selected_state)
#     if query:
#         data = data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
        
#     context = {
#         'data': data,
#         # 'gd_userss': gd_userss,
#         'states': states,  # Pass states list to the template
#         # 'selected_gdc': selected_gdc,
#         'selected_state': selected_state
#     }
#     return render(request,'gdc_admindashboard.html',context)

@login_required(login_url='/')
def gdc_admindashboard(request):
    query = request.POST.get('searchdata', '')
    selected_state = request.POST.get('state', '')
    
    # Save both to session so download can use them
    request.session['query'] = query
    request.session['selected_state'] = selected_state
    
    states = CorsAppGdcData.objects.values_list('state_name', flat=True).distinct().order_by('state_name')
    data = CorsAppGdcData.objects.all()
    
    if selected_state:
        data = data.filter(state_name=selected_state)
    if query:
        data = data.filter(Q(corsid__icontains=query) | Q(site_name__icontains=query) | Q(state_name__icontains=query))
        
    context = {
        'data': data,
        'states': states,
        'selected_state': selected_state
    }
    return render(request, 'gdc_admindashboard.html', context)

@login_required(login_url='/')
def sgw_gdc_download_csv(request):
    query = request.session.get('query', '')
    selected_state = request.session.get('selected_state', '')
    
    gdc_data = CorsAppGdcData.objects.all()
    
    # Mirror the exact same filtering logic as gdc_admindashboard
    if selected_state:
        gdc_data = gdc_data.filter(state_name=selected_state)
    if query:
        gdc_data = gdc_data.filter(
            Q(corsid__icontains=query) | 
            Q(site_name__icontains=query) | 
            Q(state_name__icontains=query)
        )
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'CORS ID', 'State Name', 'Site Name', 'Site Code', 'District Name',
        'Tahsil Name', 'PIN Code', 'Authorised Person name & Designation',
        'Authorised Person Contact No.', 'Last Date of Visit', 'Inspection Remark',
        'Image East', 'Image West', 'Image North', 'Image South', 'Status'
    ])
    for data in gdc_data:
        writer.writerow([
            data.corsid, data.state_name, data.site_name, data.site_code,
            data.dist_name, data.tahsil_name, data.address, data.pin_code,
            data.person_of_gdc, data.contact_no_of_gdc, data.last_date_of_gdc_visit,
            data.remark,
            data.image_east.url if data.image_east else 'No Image Available',
            data.image_west.url if data.image_west else 'No Image Available',
            data.image_north.url if data.image_north else 'No Image Available',
            data.image_south.url if data.image_south else 'No Image Available',
            data.status
        ])
    return response


# @login_required(login_url='/')
# def sgw_gdc_download_csv(request):
#     query = request.session.get('query')
#     selected_state = request.session.get('selected_state')
#     gdc_data = CorsAppGdcData.objects.all()
#     if query:
#         gdc_data = gdc_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
#     elif selected_state:
#         gdc_data = gdc_data.filter(state_name=selected_state)      
#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
#     writer = csv.writer(response)
#     writer.writerow(['CORS ID', 'State Name',  'Site Name', 'Site Code', 'District Name','Tahsil Name','PIN Code','Authorised Person name & Designation','Authorised Person Contact No.','Last Date of Visit','Inspection Remark','Image East Uploaded By The Field Team','Image West Uploaded By The Field Team','Image North Uploaded By The Field Team','Image South Uploaded By The Field Team','Status'])
#     for data in gdc_data:
#         writer.writerow([data.corsid, data.state_name, data.site_name, data.site_code, data.dist_name,data.tahsil_name,data.address,data.pin_code,data.person_of_gdc,data.contact_no_of_gdc,data.last_date_of_gdc_visit,data.remark,
#                         data.image_east.url if data.image_east else 'No Image Available', 
#                         data.image_west.url if data.image_west else 'No Image Available', 
#                         data.image_north.url if data.image_north else 'No Image Available', 
#                         data.image_south.url if data.image_south else 'No Image Available',
#                         data.status
#                     ])
#     return response  



def vendor_datalog(request):
    corsid = request.POST.get('corsid')
    startdate = request.POST.get('startdate')
    enddate = request.POST.get('enddate')
    request.session['corsid'] = corsid
    request.session['startdate'] = startdate
    request.session['enddate'] = enddate
    if corsid:
        data  = CorsAppVendorDataBackup.objects.filter(corsid=corsid)
    else:    
        data  = CorsAppVendorDataBackup.objects.filter(vendor_time__range=[startdate, enddate])
    
    
    context = {
        'datasss':data
    }
    return render(request,'vendordata_download.html',context)




def vendor_datatext_file(request):
    if request.method == 'GET':
        corsid = request.session.get('corsid')
        startdate = request.session.get('startdate')
        enddate = request.session.get('enddate')
        if corsid:
           vendor_data  = CorsAppVendorDataBackup.objects.filter(corsid=corsid)
        else:    
           vendor_data  = CorsAppVendorDataBackup.objects.filter(vendor_time__range=[startdate, enddate])
        text_content = ""
        for i in vendor_data:
            text_content += f"CORS ID: {i.corsid}\n"
            text_content += f"Site Name: {i.site_name}\n"
            text_content += f"State: {i.state_name}\n"
            text_content += f"Date of Monumentation: {i.date_of_monumentation}\n"
            text_content += f"Date of Installation: {i.date_of_installation}\n"
            text_content += f"Station Status: {i.station_status}\n"
            text_content += f"Antenna Type and Serial No.: {i.antenna_type_and_serial_no}\n"
            text_content += f"Date of Installation of Antenna: {i.date_of_installation_of_antenna}\n"
            text_content += f"Offset Parameter of Antenna: {i.offset_parameter_of_antenna}\n"
            text_content += f"Height of Bottom of Antenna from Base of Pillar (cm): {i.height_of_bottom_of_antenna_from_base_of_pillar}\n"
            text_content += f"Height of Bottom of Antenna from Top of Base Plate (cm): {i.height_of_bottom_of_antenna_from_top_of_base_plate}\n"
            text_content += f"Height of Bottom of Antenna from Solar Panel Lower Angle Bottom (cm): {i.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom}\n"
            text_content += f"Dimension of Pillar (H*W*B) in cm: {i.dimension_of_pillar}\n"
            text_content += f"Dimension of Pedestal (H*W*B) in cm: {i.dimension_of_pedestal}\n"
            text_content += f"GNSS Data Logging Interval is 1 second: {i.logging_interval_of_gnss_data}\n"
            text_content += f"GNSS Data Frequencies: {i.gnss_data_frequencies}\n"
            text_content += f"Electricity Provider Name & Connection No: {i.electricity_provider}\n"
            text_content += f"Two No. of solar Panels (60 W): {i.twonumber_of_solar_panels}\n"
            text_content += f"Serial No. of Solar Panel 1 and 2: {i.serial_no_of_solar_panels1and2}\n"
            text_content += f"2 No. of Batteries (12V) (DC): {i.batteries_12v_2}\n"
            text_content += f"Company Name and Serial No. of Batteries: {i.company_name_and_no_of_batteries}\n"
            text_content += f"Company Name of SIM1 & Mobile No.: {i.company_name_of_sim1}\n"
            text_content += f"Company Name of SIM2 & Mobile No.: {i.company_name_of_sim2}\n"
            text_content += f"Company Name and Serial No. of Broadband: {i.company_name_and_no_of_broadband}\n"
            text_content += f"Broadband Plan Validity: {i.broadband_plan_validity}\n"
            text_content += f"Receiver Model name and Serial No.: {i.receiver_model_name_and_serial_no}\n"
            text_content += f"Date of Installation of Receiver and Firmware: {i.date_of_installation_of_receiver_and_firmware}\n"
            text_content += f"Date of Installation of Radome and Serial No: {i.date_of_installation_of_radome_and_serial_no}\n"
            text_content += f"Serial No. of Meteorological Sensor if any: {i.serial_no_of_meteorological_sensor}\n"
            text_content += f"Date of Installation of Meteorological Sensor: {i.date_of_installation_of_meteorological_sensor}\n"
            text_content += f"Meteorological Sensor Type and Firmware: {i.meteorological_sensor_type_and_firmware}\n"
            text_content += f"Last Date of Site Visit: {i.last_date_of_site_visit}\n"
            text_content += f"Operation & Maintainance Remark: {i.operationmaintainanceremark}\n"
            text_content += f"Image East Uploaded By The Service Provider: {i.image_east}\n"
            text_content += f"Image West Uploaded By The Service Provider: {i.image_west}\n"
            text_content += f"Image North Uploaded By The Service Provider: {i.image_north}\n"
            text_content += f"Image South Uploaded By The Service Provider: {i.image_south}\n"
            text_content += f"Data Update Time: {i.vendor_time}\n"
            text_content += f"Status: {i.status}\n"
            text_content += "\n"

        # Create the response
        response = HttpResponse(text_content, content_type='text/plain')
        response['Content-Disposition'] = 'attachment; filename="Vendor_data.txt"'
        return response


@login_required(login_url='/')
def control_centerlog(request):
    corsid = request.POST.get('corsid')
    startdate = request.POST.get('startdate')
    enddate = request.POST.get('enddate')
    request.session['corsid'] = corsid
    request.session['startdate'] = startdate
    request.session['enddate'] = enddate
    if corsid:
        data  = CorsAppCentreDataBackup.objects.filter(corsid=corsid)
    else:    
        data  = CorsAppCentreDataBackup.objects.filter(updatetime__range=[startdate, enddate])
        
    context = {
        'data':data 
    }
    return render(request,'controlcentre_log.html',context)


def control_centerlogdownload(request):
    if request.method == 'GET':
        corsid = request.session.get('corsid')
        startdate = request.session.get('startdate')
        enddate = request.session.get('enddate')
        if corsid:
           control_data = CorsAppCentreDataBackup.objects.filter(corsid=corsid)
        else:    
           control_data  = CorsAppCentreDataBackup.objects.filter(updatetime__range=[startdate, enddate])
        text_content = ""
        for gdc in control_data:
            text_content += f"CORS ID: {gdc.corsid}\n"
            text_content += f"State Name: {gdc.state}\n"
            text_content += f"Site Name: {gdc.site_name}\n"
            text_content += f"Site Code: {gdc.site_code}\n"
            text_content += f"Latitude of Site (DMS): {gdc.coordinates_of_sites_dms_lat}\n"
            text_content += f"Longitude of Site (DMS): {gdc.coordinates_of_sites_dms_long}\n"
            text_content += f"Ellipsoid Height (m): {gdc.coordinates_of_sites_dms_elp_height}\n"
            text_content += f"Vendor Username: {gdc.vendor_username}\n"
            text_content += f"GD Username: {gdc.gdc_username}\n"
            text_content += f"Data Update Time: {gdc.updatetime}\n"
            text_content += f"Status: {gdc.status}\n"
            # Add other fields as needed
            text_content += "\n"  
        response = HttpResponse(text_content, content_type='text/plain')
        response['Content-Disposition'] = 'attachment; filename="CORSProcessingandMonitoringCentre_data.txt"'
        return response


@login_required(login_url='/')
def gdc_log(request):
    if request.method =='POST':
        corsid = request.POST['corsid']
        startdate = request.POST.get('startdate')
        enddate = request.POST.get('enddate')
        request.session['corsid'] = corsid
        request.session['startdate'] = startdate
        request.session['enddate'] = enddate
        if corsid:
           gdc_data  = CorsAppGdcDataBackup.objects.filter(corsid=corsid)
        else:    
           gdc_data  = CorsAppGdcDataBackup.objects.filter(updatetime__range=[startdate, enddate])
        context = {
            'gdc_data':gdc_data
        }
        return render(request,'gd_log.html',context)
    return render(request,'gd_log.html')



def gdc_logdownload_text_file(request):
    if request.method == 'GET':
        corsid = request.session.get('corsid')
        startdate = request.session.get('startdate')
        enddate = request.session.get('enddate')
        if corsid:
           gdc_data  = CorsAppGdcDataBackup.objects.filter(corsid=corsid)
        else:    
           gdc_data  = CorsAppGdcDataBackup.objects.filter(updatetime__range=[startdate, enddate])
        text_content = []
        for gdc in gdc_data:
            text_content += f"CORS ID: {gdc.corsid}\n"
            text_content += f"State Name: {gdc.state_name}\n"
            text_content += f"Site Name: {gdc.site_name}\n"
            text_content += f"Site Code: {gdc.site_code}\n"
            text_content += f"Dist Name: {gdc.dist_name}\n"
            text_content += f"Tahsil Name: {gdc.tahsil_name}\n"
            text_content += f"Address: {gdc.address}\n"
            text_content += f"Pin Code: {gdc.pin_code}\n"
            text_content += f"GDC Name: {gdc.gdc_name}\n"
            text_content += f"AUTHORISED PERSON NAME & DESIGNATION: {gdc.person_of_gdc}\n"
            text_content += f"Authorised Person Contact No: {gdc.contact_no_of_gdc}\n"
            text_content += f"LAST DATE OF VISIT: {gdc.last_date_of_gdc_visit}\n"
            text_content += f"Inspection Remark: {gdc.remark}\n"
            
            # Adding clickable links to the images
            text_content += f"Image East Uploaded By The Field Team: {gdc.image_east.url if gdc.image_east else 'No Image Available'}\n"
            text_content += f"Image West Uploaded By The Field Team: {gdc.image_west.url if gdc.image_west else 'No Image Available'}\n"
            text_content += f"Image North Uploaded By The Field Team: {gdc.image_north.url if gdc.image_north else 'No Image Available'}\n"
            text_content += f"Image South Uploaded By The Field Team: {gdc.image_south.url if gdc.image_south else 'No Image Available'}\n"
            text_content += f"Data Update Time: {gdc.updatetime}\n"
            text_content += f"Status: {gdc.status}\n"
            text_content += f"Last Update By: {gdc.lastupdateby}\n"
            
            text_content += "\n"

        response = HttpResponse(text_content, content_type='text/plain')
        response['Content-Disposition'] = 'attachment; filename="gddata.txt"'
        return response

# @login_required(login_url='/')
# def showdata_asg(request):
#     query = request.POST.get('query', '')
#     data =CorsAppCentreData.objects.all()
#     if query:
#         data = data.filter(Q(state__icontains=query) | Q(gdc_username__icontains=query) | Q(corsid__icontains=query))
#     return render(request,'showdata_asg.html',{'data':data})

# @login_required(login_url='/')
# def showdata_asg_gd_data(request):
#     query = request.POST.get('query', '')
#     data =CorsAppGdcData.objects.all()
#     if query:
#         data = data.filter(Q(state_name__icontains=query) | Q(dist_name__icontains=query) | Q(corsid__icontains=query)| Q(site_code__icontains=query))
#     return render(request,'showdata_asg_gdc.html',{'data':data})

# @login_required(login_url='/')
# def showdata_asg_vendor_data(request):
#     data =CorsAppVendorData.objects.all()
#     return render(request,'showdata_asg_vendor.html',{'data':data})

@login_required(login_url='/')
def showdata_asg(request):
    query = request.POST.get('searchdata', '')
    request.session['query'] = query          # ← add this
    data = CorsAppCentreData.objects.all()
    if query:
        data = data.filter(Q(state__icontains=query) | Q(gdc_username__icontains=query) | Q(corsid__icontains=query)| Q(site_code__icontains=query)| Q(site_name__icontains=query))
    return render(request, 'showdata_asg.html', {'data': data, 'query': query})


@login_required(login_url='/')
def showdata_asg_gd_data(request):
    query = request.POST.get('searchdata', '')
    request.session['query'] = query          # ← add this
    data = CorsAppGdcData.objects.all()
    if query:
        data = data.filter(Q(state_name__icontains=query) | Q(dist_name__icontains=query) | Q(corsid__icontains=query) | Q(site_code__icontains=query) | Q(site_name__icontains=query) | Q(corson__icontains=query))
    return render(request, 'showdata_asg_gdc.html', {'data': data, 'query': query})


@login_required(login_url='/')
def showdata_asg_vendor_data(request):
    query = request.POST.get('searchdata', '')
    request.session['query'] = query          # ← add this
    data = CorsAppVendorData.objects.all()
    if query:
        data = data.filter(Q(state_name__icontains=query) | Q(corsid__icontains=query) | Q(site_name__icontains=query))
    return render(request, 'showdata_asg_vendor.html', {'data': data, 'query': query})




@login_required(login_url='/')
def sgw_cors_download_csv(request):
    query = request.session.get('query')
    selected_state = request.session.get('selected_state')
    
    if query:
        data = CorsAppCentreData.objects.filter(
            Q(state__icontains=query) |
            Q(corsid__icontains=query) |
            Q(site_name__icontains=query) |
            Q(site_code__icontains=query) |
            Q(vendor_username__icontains=query) |
            Q(gdc_username__icontains=query)
        )
    elif selected_state:
        data = CorsAppCentreData.objects.filter(state=selected_state)    
    else:
        data = CorsAppCentreData.objects.all()

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="cors_data.csv"'

    writer = csv.writer(response)
    writer.writerow(['CorsID', 'State', 'Site Name', 'Site Code', 'Latitude of Site (DMS)', 'Longitude of Site (DMS)', 'Ellipsoid Height (m)', 'Vendor Username', 'GDC Username','Status'])

    for item in data:
        
        writer.writerow([item.corsid, item.state, item.site_name, item.site_code, item.coordinates_of_sites_dms_lat, item.coordinates_of_sites_dms_long, item.coordinates_of_sites_dms_elp_height, item.vendor_username, item.gdc_username,item.status])

    return response
     





@login_required(login_url='/')
def sgw_vendor_download_csv(request):
    query = request.session.get('query')
    vendor_data = CorsAppVendorData.objects.all()
    if query:
        vendor_data = vendor_data.filter(Q(corsid__icontains=query)|Q(site_name__icontains=query)|Q(state_name__icontains=query))
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="vendor_data.csv"'

    writer = csv.writer(response)
 
    writer.writerow([
        'CORS ID', 'Site Name', 'State', 'Date of Monumentation', 'Date of Installation', 'Station Status', 
        'Antenna Type and Serial No.', 'Date of Installation of Antenna', 'Offset Parameter of Antenna', 
        'Height of Bottom of Antenna from Base of Pillar (cm)', 'Height of Bottom of Antenna from Top of Base Plate (cm)', 
        'Height of Bottom of Antenna from Solar Panel Lower Angle Bottom (cm)', 'Dimension of Pillar (H*W*B) in cm', 
        'Dimension of Pedestal (H*W*B) in cm', 'GNSS Data Logging Interval is 1 second', 'GNSS Data Frequencies', 
        'Electricity Provider Name & Connection No', 'Two No. of Solar Panels (60 W)', 'Serial No. of Solar Panel 1 and 2', 
        '2 No. of Batteries (12V) (DC)', 'Company Name and Serial No. of Batteries', 'Company Name of SIM1 & Mobile No.', 
        'Company Name of SIM2 & Mobile No.', 'Company Name and Serial No. of Broadband', 'Broadband Plan Validity', 
        'Receiver Model name and Serial No.', 'Date of Installation of Receiver and Firmware', 
        'Date of Installation of Radome and Serial No', 'Serial No. of Meteorological Sensor if any', 
        'Date of Installation of Meteorological Sensor', 'Meteorological Sensor Type and Firmware', 
        'Last Date of Site Visit', 'Operation & Maintenance Remark', 'Image East', 'Image West', 'Image North', 
        'Image South','Status'
    ])


    for data in vendor_data:
        writer.writerow([
            data.corsid, data.site_name, data.state_name, data.date_of_monumentation, data.date_of_installation, 
            data.station_status, data.antenna_type_and_serial_no, data.date_of_installation_of_antenna, 
            data.offset_parameter_of_antenna.url if data.offset_parameter_of_antenna else 'No File Available', 
            data.height_of_bottom_of_antenna_from_base_of_pillar, data.height_of_bottom_of_antenna_from_top_of_base_plate, 
            data.height_of_bottom_of_antenna_from_solar_panel_lower_angle_bottom, data.dimension_of_pillar, 
            data.dimension_of_pedestal, data.logging_interval_of_gnss_data, data.gnss_data_frequencies, 
            data.electricity_provider, data.twonumber_of_solar_panels, data.serial_no_of_solar_panels1and2, 
            data.batteries_12v_2, data.company_name_and_no_of_batteries, data.company_name_of_sim1, 
            data.company_name_of_sim2, 
            data.company_name_and_no_of_broadband, data.broadband_plan_validity, data.receiver_model_name_and_serial_no, 
            data.date_of_installation_of_receiver_and_firmware, data.date_of_installation_of_radome_and_serial_no, 
            data.serial_no_of_meteorological_sensor, data.date_of_installation_of_meteorological_sensor, 
            data.meteorological_sensor_type_and_firmware, data.last_date_of_site_visit, 
            data.operationmaintainanceremark, data.image_east.url if data.image_east else 'No Image Available', 
            data.image_west.url if data.image_west else 'No Image Available', 
            data.image_north.url if data.image_north else 'No Image Available', 
            data.image_south.url if data.image_south else 'No Image Available',
            data.status
        ])

    return response    


@login_required(login_url='/')
def add_other_department_data(request):
    date = datetime.now()
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username

    if request.method == 'POST':
        try:
            latitude = float(request.POST.get('latitude'))
            longitude = float(request.POST.get('longitude'))
        except ValueError:
            error_message = 'Please enter Latitude & Longitude in DD format'
            return render(request, 'add_other_department_data.html', {'error': error_message})
        data = {
            'departmentname': request.POST.get('departmentname'),
            'latitude': latitude,
            'longitude': longitude,
            'premise_address': request.POST.get('premise_address'),
            'present_status': request.POST.get('monument_stabilitys'),
            'city': request.POST.get('city'),
            'district': request.POST.get('district'),
            'pin_code': request.POST.get('pin_code'),
            'state': request.POST.get('state'),
            'monument_type': request.POST.get('monument_type'),
            'monument_stability': request.POST.get('monument_stability'),
            'gnss_receiver_make_and_model': request.POST.get('gnss_receiver_make_and_model'),
            'gnss_antenna_make_and_model': request.POST.get('gnss_antenna_make_and_model'),
            'obstructions_to_antenna': request.POST.get('obstructions_to_antenna'),
            'persion_contact_no': request.POST.get('persion_contact_no'),
            'persion_name': request.POST.get('persion_name'),
            'power': request.POST.get('power'),
            'probable_multipath_and_electro_megnetic_interference': request.POST.get('probable_multipath_and_electro_megnetic_interference'),
            'probablemultipath': request.POST.get('probablemultipath'),
            'data_transmission': request.POST.get('data_transmission'),
            'online_transmission': request.POST.get('online_transmission'),
            'availability_of_gsm_4g_connection': request.POST.get('availability_of_gsm_4g_connection'),
            'availability_of_broadband_connection': request.POST.get('availability_of_broadband_connection'),
            'availability_of_electric_surge_or_lightening_conductors': request.POST.get('availability_of_electric_surge_or_lightening_conductors'),
            'access_control': request.POST.get('access_control'),
            'operation_and_maintenance': request.POST.get('operation_and_maintenance'),
            'gdc_username': username,
            'updatetime':date
            

        }
        
        
        if data['monument_type'] == 'Other':
            other_monument_type = request.POST.get('other_monument_type')
            data['monument_type'] = other_monument_type

        if data['departmentname'] == 'Other':
            any_departmentname = request.POST.get('any_departmentname')
            data['departmentname'] = any_departmentname
    

        if data['probable_multipath_and_electro_megnetic_interference'] == 'Yes':
            additional_info = request.POST.get('additional_info')
            data['probable_multipath_and_electro_megnetic_interference'] = additional_info  
        
        if data['probablemultipath'] == 'Yes':
            probablemultipath_additional_info = request.POST.get('probablemultipath_additional_info')
            data['probablemultipath'] = probablemultipath_additional_info
        images = {
            'image_east': request.FILES.get('image_east'),
            'image_west': request.FILES.get('image_west'),
            'image_north': request.FILES.get('image_north'),
            'image_south': request.FILES.get('image_south'),
            'pdf_form': request.FILES.get('pdf_form'),
        }
       
        instance = CorsAppCorsInventoryForOther(**data, **images)
        instance.save()

        return redirect('show_other_department_data') 
    return render(request, 'add_other_department_data.html')

@login_required(login_url='/')
def sgw_otherdepartment_data(request):
    selected_gdc = request.POST.get('gdc_user', '')  
    selected_state = request.POST.get('state', '')  
    request.session['selected_gdc'] = selected_gdc 
    request.session['selected_state'] = selected_state 
    gd_userss = User.objects.filter(gdc=True).order_by('username')
    states = CorsAppCorsInventoryForOther.objects.values_list('state', flat=True).distinct().order_by('state')

    data = CorsAppCorsInventoryForOther.objects.all()
    if selected_gdc:
        data = data.filter(gdc_username=selected_gdc)
    if selected_state:
        data = data.filter(state=selected_state)
    context ={
        'data': data,
        'gd_userss': gd_userss,
        'states': states,  
        'selected_gdc': selected_gdc,
        'selected_state': selected_state

    }
    return render(request,'sgw_otherdepartmentdata.html',context)

@login_required(login_url='/')
def admin_otherdepartment_data(request):
    selected_gdc = request.POST.get('gdc_user', '')  
    selected_state = request.POST.get('state', '')   
    gd_userss = User.objects.filter(gdc=True)
    states = CorsAppCorsInventoryForOther.objects.values_list('state', flat=True).distinct()

    data = CorsAppCorsInventoryForOther.objects.all()
    if selected_gdc:
        data = data.filter(gdc_username=selected_gdc)
    if selected_state:
        data = data.filter(state=selected_state)
    context ={
        'data': data,
        'gd_userss': gd_userss,
        'states': states,  
        'selected_gdc': selected_gdc,
        'selected_state': selected_state

    }
    return render(request,'admin_otherdepartmentdata.html',context)    

@login_required(login_url='/')
def show_other_department_data(request):
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username
    inventory = CorsAppCorsInventoryForOther.objects.filter(gdc_username=username)
    return render(request,'show_other_department_data.html',{'inventory':inventory})

def delete_otherdepartment(request,id):
    instance = CorsAppCorsInventoryForOther.objects.get(id=id)
    instance.delete()
    return redirect('sgw_otherdepartment_data')


def download_other_department_data(request):
    user_id = request.session.get('user_id')
    selected_gdc = request.session.get('selected_gdc')
    selected_state = request.session.get('selected_state')
    user = User.objects.get(id=user_id)
    username = user.username
    if username == 'admin' or username=='OC_SGW':
        if selected_gdc and selected_state:
            data = CorsAppCorsInventoryForOther.objects.filter(
                gdc_username=selected_gdc,
                state=selected_state
            )
        elif selected_state:
            data = CorsAppCorsInventoryForOther.objects.filter(
                state=selected_state
            )
        elif selected_gdc:
            data = CorsAppCorsInventoryForOther.objects.filter(
                gdc_username=selected_gdc
            )
        else:
            data = CorsAppCorsInventoryForOther.objects.all()
    else:     
       data = CorsAppCorsInventoryForOther.objects.filter(gdc_username=username)
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="other_department_data.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'Department Name', 'Latitude', 'Longitude', 'Premise Address', 'City', 
        'District', 'State', 'Monument Type', 'Monument Stability', 
        'GNSS Receiver Make and Model', 'GNSS Antenna Make and Model', 
        'Obstructions to Antenna', 'Person Contact No', 'Person Name', 
        'Power', 'Probable Multipath and Electromagnetic Interference', 
        'Probable Multipath', 'Data Transmission', 'Online Transmission', 
        'Availability of GSM/4G Connection', 'Availability of Broadband Connection',
        'Availability of Electric Surge or Lightning Conductors', 
        'Access Control', 'Operation and Maintenance', 'GDC Username'
    ])
    for item in data:
        writer.writerow([
            item.departmentname, item.latitude, item.longitude, 
            item.premise_address, item.city, item.district, 
            item.state, item.monument_type, item.monument_stability, 
            item.gnss_receiver_make_and_model, item.gnss_antenna_make_and_model, 
            item.obstructions_to_antenna, item.persion_contact_no, 
            item.persion_name, item.power, 
            item.probable_multipath_and_electro_megnetic_interference, 
            item.probablemultipath, item.data_transmission, 
            item.online_transmission, item.availability_of_gsm_4g_connection, 
            item.availability_of_broadband_connection, 
            item.availability_of_electric_surge_or_lightening_conductors, 
            item.access_control, item.operation_and_maintenance, 
            item.gdc_username
        ])
    return response

######################################################################## qu plot data code ###############################################################################


import os
from django.shortcuts import render
from .models import *

from django.conf import settings
from PIL import Image
from django.http import HttpResponse
from django.http import HttpResponse
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet
from io import BytesIO
from django.http import JsonResponse




# def display_Images(request):
#     # Get the path to qc_plots and qc_Plots_UP directory within MEDIA_ROOT
#     qc_plots_path = os.path.join(settings.MEDIA_ROOT, 'qc_plots')
#     # qc_plots_up_path = os.path.join(settings.MEDIA_ROOT, 'qc_plots_up')
#     try:
#         # List site folders in qc_plots directory
#         site_folders = os.listdir(qc_plots_path)
#         # site_folders_1 = os.listdir(qc_plots_path, "MP")
#         # site_folders_2 = os.listdir( qc_plots_up_path, "UP")
#         # site_folders_1 = [(folder, "MP") for folder in os.listdir(qc_plots_path)]
#         # site_folders_2 = [(folder, "UP") for folder in os.listdir(qc_plots_up_path)]
#         # site_folders = site_folders_1 + site_folders_2
        
#         for site_code, state in site_folders:
            
#             # Construct full path to site folder
#             if state == "MP":
#                 site_folder_path = os.path.join(qc_plots_path, site_code)
#             elif state == "UP":
#                 site_folder_path = os.path.join(qc_plots_path, site_code)

#             if os.path.isdir(site_folder_path):
#                 # List PNG images in the site folder
#                 png_images = [image for image in os.listdir(site_folder_path) if image.lower().endswith('.png')]
                
#                 # Check if there are at least 4 PNG images
#                 if len(png_images) >= 4:
#                     # state = "MP" 
#                      # Fetch site_name from District model based on site_code
#                     district = District.objects.filter(name=site_code).first()
#                     site_name = district.site_name if district else ""
#                     coordinates = " "

#                     # Create Plot_data instance
#                     plot_data = Plot_data.objects.create(
#                         state=state,
#                         site_code=site_code,
#                         site_name =site_name,
#                         coordinates=coordinates,
#                         image_Cycle_Slip_PLOT=os.path.join('qc_plots', site_code, png_images[0]),
#                         image_MP_PLOT=os.path.join('qc_plots', site_code, png_images[1]),
#                         image_Percentage_Observation=os.path.join('qc_plots', site_code, png_images[2]),
#                         image_TS_PLOT=os.path.join('qc_plots', site_code, png_images[3])
#                     #     image_Cycle_Slip_PLOT=os.path.join('qc_plots' if state == "MP" else 'qc_plots_up', site_code, png_images[0]),
#                     #     image_MP_PLOT=os.path.join('qc_plots' if state == "MP" else 'qc_plots_up', site_code, png_images[1]),
#                     #     image_Percentage_Observation=os.path.join('qc_plots' if state == "MP" else 'qc_plots_up', site_code, png_images[2]),
#                     #     image_TS_PLOT=os.path.join('qc_plots' if state == "MP" else 'qc_plots_up', site_code, png_images[3])
#                     )
                    
#                     # Save the instance
                    
#                     plot_data.save()
                   
#     except FileNotFoundError:
#         # Handle the case where qc_plots directory does not exist
#         pass
    
#     return render(request, 'Display_Images.html')


 
    
def plot_data(request):
    states = PlotAppState.objects.using('database2').all()
    data = None
    selected_state = None
    no_data_message = None
    if request.method == 'POST':
        state = request.POST.get('state')
        request.session['state'] = state 
        site_name = request.POST.get('site_name').strip()
        request.session['site_name'] = site_name 
        data = PlotAppPlotData.objects.using('database2').filter(site_name=site_name,)
        if not data:
            no_data_message = 'plot not found'
    else:
        selected_state = request.session.get('state')  # Get selected state from session
    return render(request, 'plot_data.html', {'states': states, 'selected_state': selected_state, 'data': data,'no_data_message': no_data_message})
   


def load_districts(request):
    state_id = request.GET.get('state_id')
    districts = PlotAppDistrict.objects.using('database2').filter(state_id=state_id).order_by('site_name')
    return JsonResponse(list(districts.values('id', 'site_name')), safe=False)




def generate_pdf(request):
    state_id = request.session.get('state')
    site_name = request.session.get('site_name')

    if not site_name or not state_id:
        return HttpResponse("site_name or state not found in session.", status=400)

    state_data = PlotAppState.objects.using('database2').filter(id=state_id).values_list('name', flat=True).first()
    if not state_data:
        return HttpResponse("State not found.", status=400)
    
    # Fetch site code and coordinates from SiteData model based on site_name
    site_data = PlotAppSitedata.objects.using('database2').filter(site_name=site_name).first()
    if not site_data:
        return HttpResponse("Site data not found.", status=400)
    
    site_code = site_data.site_code
    coordinates = f"Lat: {site_data.coordinates_of_sites_dms_lat}, Long: {site_data.coordinates_of_sites_dms_long}, Height: {site_data.coordinates_of_sites_dms_elp_height}"
    
    
    data = PlotAppPlotData.objects.using('database2').filter(site_name=site_name)
    
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{site_name}_data.pdf"'
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []

    # Add site code, coordinates, state, and site name as text elements
    styles = getSampleStyleSheet()
    site_code_text = f"Site Code: {site_code}"
    state_text = f"State: {state_data}"
    site_text = f"Site Name: {site_name}"
    coordinates_text = f"Coordinates: {coordinates}"
    elements.append(Paragraph(site_code_text, styles['Normal']))
    elements.append(Paragraph(state_text, styles['Normal']))
    elements.append(Paragraph(site_text, styles['Normal']))
    elements.append(Paragraph(coordinates_text, styles['Normal']))
    elements.append(Paragraph("<br/> <br/>", styles['Normal'])) # Add some space after the texts
    
    # Add images 
    for item in data:
        image_path = item.image_Cycle_Slip_PLOT.path
        image = Image(image_path, width=360, height=260)
        elements.append(image)
        
        image_path = item.image_MP_PLOT.path
        image = Image(image_path, width=360, height=260)
        elements.append(image)
        
        image_path = item.image_Percentage_Observation.path
        image = Image(image_path, width=360, height=260)
        elements.append(image)
        
        image_path = item.image_TS_PLOT.path
        image = Image(image_path, width=360, height=260)
        elements.append(image)

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    
    response.write(pdf_bytes)
    return response




# def directordashbaord(request):
#     user_id = request.session.get('user_id')
#     user = User.objects.get(id=user_id)
#     username = user.username
#     data = CorsAppGdcData.objects.filter(gd_director_name=username)
#     context = {
#         'data':data
#     }
#     return render(request,'directordashboard.html',context)

def directordashbaord(request):
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    request.user = user
    username = user.username

    data = CorsAppGdcData.objects.filter(gd_director_name=username)

    if request.method == 'POST':
        searchdata = request.POST.get('searchdata', '').strip()
        if searchdata:
            request.session['director_query'] = searchdata  # ← SAVE TO SESSION
            from django.db.models import Q
            data = data.filter(
                Q(corsid__icontains=searchdata) |
                Q(site_name__icontains=searchdata) |
                Q(dist_name__icontains=searchdata) |
                Q(state_name__icontains=searchdata) |
                Q(corson__icontains=searchdata)
            )
    else:
        request.session['director_query'] = ''  # ← CLEAR ON NORMAL LOAD

    context = {
        'data': data,
        'user': user,
    }
    return render(request, 'directordashboard.html', context)


    # ↓ THIS IS THE KEY FIX — set request.user so template sees correct user
    request.user = user

    context = {
        'data': data,
        'user': user,
    }
    return render(request, 'directordashboard.html', context)



def gdcdownload_csv(request):
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username

    gdc_data = CorsAppGdcData.objects.filter(gd_director_name=username)

    # ← USE DIRECTOR SESSION QUERY
    query = request.session.get('director_query', '').strip()
    if query:
        from django.db.models import Q
        gdc_data = gdc_data.filter(
            Q(corsid__icontains=query) |
            Q(site_name__icontains=query) |
            Q(dist_name__icontains=query) |
            Q(state_name__icontains=query) |
            Q(corson__icontains=query)            
        )

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'CORS ID', 'State Name', 'Site Name', 'District Name',
        'Tahsil Name', 'Address', 'PIN Code', 'Person of GDC',
        'Contact No', 'Last Date of Visit', 'Inspection Remark',
        'Image East', 'Image West', 'Image North', 'Image South', 'Status'
    ])
    for data in gdc_data:
        writer.writerow([
            data.corsid, data.state_name, data.site_name, data.dist_name,
            data.tahsil_name, data.address, data.pin_code, data.person_of_gdc,
            data.contact_no_of_gdc, data.last_date_of_gdc_visit, data.remark,
            data.image_east.url if data.image_east else 'No Image Available',
            data.image_west.url if data.image_west else 'No Image Available',
            data.image_north.url if data.image_north else 'No Image Available',
            data.image_south.url if data.image_south else 'No Image Available',
            data.status
        ])
    return response



# def gdcdownload_csv_for_gdc(request):
#     user_id = request.session.get('user_id')
#     user = User.objects.get(id=user_id)
#     username = user.username

#     # Use gdc_name instead of assigned_to
#     gdc_data = CorsAppGdcData.objects.filter(gdc_name=username)

#     query = request.session.get('gdc_query', '').strip()
#     if query:
#         from django.db.models import Q
#         gdc_data = gdc_data.filter(
#             Q(corsid__icontains=query) |
#             Q(site_name__icontains=query) |
#             Q(dist_name__icontains=query) |
#             Q(state_name__icontains=query) |
#             Q(corson__icontains=query)
#         )

#     response = HttpResponse(content_type='text/csv')
#     response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
#     writer = csv.writer(response)
#     writer.writerow([
#         'CORS ID', 'State Name', 'Site Name', 'District Name',
#         'Tahsil Name', 'Address', 'PIN Code', 'Person of GDC',
#         'Contact No', 'Last Date of Visit', 'Inspection Remark',
#         'Image East', 'Image West', 'Image North', 'Image South',
#         'Director Status', 'Director Remark', 'G&RB Status', 'G&RB Remark'
#     ])
#     for data in gdc_data:
#         writer.writerow([
#             data.corsid, data.state_name, data.site_name, data.dist_name,
#             data.tahsil_name, data.address, data.pin_code, data.person_of_gdc,
#             data.contact_no_of_gdc, data.last_date_of_gdc_visit, data.remark,
#             data.image_east.url if data.image_east else 'No Image Available',
#             data.image_west.url if data.image_west else 'No Image Available',
#             data.image_north.url if data.image_north else 'No Image Available',
#             data.image_south.url if data.image_south else 'No Image Available',
#             data.director_verify_status, data.dir_remark,
#             data.status, data.gnrb_remark
#         ])
#     return response

def gdcdownload_csv_for_gdc(request):
    user_id = request.session.get('user_id')
    user = User.objects.get(id=user_id)
    username = user.username

    # Mirror the exact same logic from gdc_dashboard
    if username == 'Geodetic & Research Branch':
        user_data = CorsAppCentreData.objects.values('corsid', 'gdc_username')
    else:
        user_data = CorsAppCentreData.objects.filter(gdc_username=username).values('corsid', 'gdc_username')

    corsids = [item['corsid'] for item in user_data]
    gdc_data = CorsAppGdcData.objects.filter(corsid__in=corsids)

    # Build the same list of dicts as in gdc_dashboard
    gdc_data_with_username = []
    for data in gdc_data:
        gdc_username = next((item['gdc_username'] for item in user_data if item['corsid'] == data.corsid), None)
        gdc_data_with_username.append({
            'corsid': data.corsid,
            'site_name': data.site_name,
            'state_name': data.state_name,
            'gdc_username': gdc_username,
            'dist_name': data.dist_name,
            'tahsil_name': data.tahsil_name,
            'pin_code': data.pin_code,
            'corson': data.corson,
            'verticality_of_antenna': data.verticality_of_antenna,
            'gdc_name': data.gdc_name,
            'person_of_gdc': data.person_of_gdc,
            'contact_no_of_gdc': data.contact_no_of_gdc,
            'last_date_of_gdc_visit': data.last_date_of_gdc_visit,
            'remark': data.remark,
            'image_east': data.image_east,
            'image_west': data.image_west,
            'image_north': data.image_north,
            'image_south': data.image_south,
            'closeup_image': data.closeup_image,
            'status': data.status,
            'address': data.address,
            'director_verify_status': data.director_verify_status,
            'dir_remark': data.dir_remark,
            'gnrb_remark': data.gnrb_remark,
        })

    # Apply the same search filter using the session query
    query = request.session.get('query', '').strip()  # same key as gdc_dashboard saves
    if query:
        gdc_data_with_username = [
            item for item in gdc_data_with_username
            if query.lower() in item['corsid'].lower() or
            query.lower() in item['site_name'].lower() or
            query.lower() in item['state_name'].lower() or
            query.lower() in item['corson'].lower()
        ]

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="gdc_data.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'CORS ID', 'State Name', 'Site Name', 'District Name',
        'Tahsil Name', 'Address', 'PIN Code', 'Person of GDC',
        'Contact No', 'Last Date of Visit', 'Inspection Remark',
        'Image East', 'Image West', 'Image North', 'Image South',
        'Director Status', 'Director Remark', 'G&RB Status', 'G&RB Remark'
    ])
    for data in gdc_data_with_username:
        writer.writerow([
            data['corsid'], data['state_name'], data['site_name'], data['dist_name'],
            data['tahsil_name'], data['address'], data['pin_code'], data['person_of_gdc'],
            data['contact_no_of_gdc'], data['last_date_of_gdc_visit'], data['remark'],
            data['image_east'].url if data['image_east'] else 'No Image Available',
            data['image_west'].url if data['image_west'] else 'No Image Available',
            data['image_north'].url if data['image_north'] else 'No Image Available',
            data['image_south'].url if data['image_south'] else 'No Image Available',
            data['director_verify_status'], data['dir_remark'],
            data['status'], data['gnrb_remark']
        ])
    return response

@csrf_exempt
def update_director_status(request):
    if request.method == "POST":

        gdcid = request.POST.get("gdcid")
        status = request.POST.get("status")          # Verified / Unverified / Return
        remark = request.POST.get("dir_remark", "").strip()

        if not gdcid or not status:
            return JsonResponse({
                "success": False,
                "message": "Invalid request"
            })

        gdc = get_object_or_404(CorsAppGdcData, gdcid=gdcid)

        # ================= RETURN CASE =================
        if status == "Return":
            gdc.director_verify_status = "Return"
            gdc.dir_remark = remark   # ✅ save/update remark

        # ================= VERIFY / UNVERIFY =================
        else:
            gdc.director_verify_status = status
            # ❌ DO NOTHING to dir_remark (keeps existing value)

        gdc.save()

        return JsonResponse({
            "success": True,
            "message": f"Status updated to {gdc.director_verify_status}"
        })

    return JsonResponse({
        "success": False,
        "message": "Invalid request method"
    })


def directorgrflogin(request):
    if request.method =='POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(username=username, password=password)
        if user is not None:
            login(request, user)
            request.session['user_id'] = user.id
            return redirect('directordashbaord')
        else:
            error_message = "Invalid username or password. Please try again."
        return render(request,'directorgrflogin.html',{'error_message':error_message})    

    return render(request,'directorgrflogin.html')   