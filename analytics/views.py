# analytics/views.py
import os
import csv
import json
import pandas as pd
from collections import defaultdict

from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.utils.decorators import method_decorator
from django.db import transaction

from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.response import Response as DRFResponse
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import status

from .models import AnalyticsResponse, UploadedFile
from .serializers import UploadedDataSerializer
from rest_framework.permissions import AllowAny



# ===== USER SIGNUP, LOGIN, LOGOUT VIEWS =====
@csrf_exempt
def signup_view(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            username = data.get('username')
            email = data.get('email')
            password = data.get('password')

            if not all([username, email, password]):
                return JsonResponse({'error': 'All fields are required.'}, status=400)

            if User.objects.filter(username=username).exists():
                return JsonResponse({'error': 'Username already exists.'}, status=400)

            user = User.objects.create_user(username=username, email=email, password=password)
            login(request, user)  # auto login
            return JsonResponse({'message': 'User registered successfully'}, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)
    return JsonResponse({'error': 'Only POST allowed'}, status=405)


@csrf_exempt
def login_view(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            username = data.get('username')
            password = data.get('password')

            user = authenticate(request, username=username, password=password)
            if user:
                login(request, user)
                return JsonResponse({
                    'message': 'Login successful',
                    'is_superuser': user.is_superuser,
                    'username': user.username
                })
            else:
                return JsonResponse({'error': 'Invalid credentials'}, status=400)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)
    return JsonResponse({'error': 'Only POST allowed'}, status=405)


@csrf_exempt
def logout_view(request):
    if request.method == 'POST':
        logout(request)
        return JsonResponse({"message": "Logged out successfully"}, status=200)
    return JsonResponse({'error': 'Only POST allowed'}, status=405)


# ===== THEME ANALYSIS HELPER FUNCTION =====
def analyze_theme_csv(file_path_or_filelike):
    try:
        # Handle CSV or Excel
        if isinstance(file_path_or_filelike, str):
            if file_path_or_filelike.endswith('.csv'):
                df = pd.read_csv(file_path_or_filelike)
            elif file_path_or_filelike.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file_path_or_filelike)
            else:
                return DRFResponse({'error': 'Unsupported file format.'}, status=400)
        else:
            if file_path_or_filelike.name.endswith('.csv'):
                df = pd.read_csv(file_path_or_filelike)
            elif file_path_or_filelike.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file_path_or_filelike)
            else:
                return DRFResponse({'error': 'Unsupported file format.'}, status=400)

        df.columns = [c.strip().lower() for c in df.columns]

        topic_aliases = {'topic', 'theme', 'themes'}
        subtopic_aliases = {'subtopic', 'sub-theme', 'subthemes'}
        response_aliases = {'response text', 'comment', 'feedback'}

        def find_column(possibles):
            for col in df.columns:
                if col in possibles:
                    return col
            return None

        topic_col = find_column(topic_aliases)
        subtopic_col = find_column(subtopic_aliases)
        response_col = find_column(response_aliases)

        if not all([topic_col, subtopic_col, response_col]):
            return DRFResponse(
                {'error': 'Required columns not found (topic, subtopic, response text).'},
                status=400
            )

        topics = defaultdict(lambda: defaultdict(int))
        response_texts_by_subtopic = defaultdict(list)

        for _, row in df.iterrows():
            topic = str(row.get(topic_col, '')).strip()
            subtopic = str(row.get(subtopic_col, '')).strip()
            response_text = str(row.get(response_col, '')).strip()
            if topic and subtopic and response_text:
                topics[topic][subtopic] += 1
                response_texts_by_subtopic[f"{topic}_{subtopic}"].append(response_text)

        # Prepare API response
        data = []
        total_responses = 0
        for topic, subtopics in topics.items():
            subthemes_list = []
            topic_total_count = 0
            all_topic_responses = []

            for subtopic, count in subtopics.items():
                responses_for_subtopic = response_texts_by_subtopic.get(f"{topic}_{subtopic}", [])
                subthemes_list.append({
                    "subtopic": subtopic,
                    "count": count,
                    "responses": responses_for_subtopic
                })
                topic_total_count += count
                all_topic_responses.extend(responses_for_subtopic)

            data.append({
                "topic": topic,
                "totalCount": topic_total_count,
                "subthemes": subthemes_list,
                "responses": all_topic_responses
            })
            total_responses += topic_total_count

        return DRFResponse({"themes": data, "totalResponses": total_responses}, status=200)

    except Exception as e:
        return DRFResponse({'error': str(e)}, status=500)


# ===== VIEW FOR UPLOADING AND ANALYZING FILES =====
@method_decorator(csrf_exempt, name='dispatch')
class UploadThemeCSV(APIView):
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        file_obj = request.FILES.get('file')
        if not file_obj:
            return DRFResponse({'error': 'No file was uploaded.'}, status=400)

        uploaded_filename = os.path.basename(file_obj.name)

        # Step 1 — Delete old file & related data if filename exists
        existing_files = UploadedFile.objects.filter(filename=uploaded_filename)
        if existing_files.exists():
            for f in existing_files:
                if f.file:
                    f.file.delete(save=False)
                f.delete()
            # Delete all old AnalyticsResponse rows
            AnalyticsResponse.objects.all().delete()

        # Step 2 — Analyze the new file
        analysis_response = analyze_theme_csv(file_obj)
        if analysis_response.status_code != 200:
            return analysis_response

        # Step 3 — Save the new file in DB
        try:
            UploadedFile.objects.create(file=file_obj, filename=uploaded_filename)
        except Exception as e:
            return DRFResponse({'error': f"Database error: {str(e)}"}, status=500)

        # Step 4 — Save new analysis results in DB
        themes_data = analysis_response.data['themes']
        all_responses_to_save = []
        for theme in themes_data:
            topic = theme['topic']
            for subtheme in theme['subthemes']:
                subtopic = subtheme['subtopic']
                for response_text in subtheme['responses']:
                    all_responses_to_save.append(AnalyticsResponse(
                        topic=topic, subtopic=subtopic, response_text=response_text
                    ))

        with transaction.atomic():
            if all_responses_to_save:
                AnalyticsResponse.objects.bulk_create(all_responses_to_save)

        return analysis_response


# ===== API VIEWS FOR GETTING DATA =====
class UploadedDataListView(ListAPIView):
    queryset = UploadedFile.objects.all().order_by('-uploaded_at')
    serializer_class = UploadedDataSerializer
    permission_classes = [AllowAny]


def theme_data(request):
    responses = AnalyticsResponse.objects.all()
    if not responses.exists():
        return JsonResponse({"themes": [], "totalResponses": 0}, status=200)

    topics = defaultdict(lambda: defaultdict(int))
    response_texts_by_subtopic = defaultdict(list)

    for res in responses:
        topics[res.topic][res.subtopic] += 1
        response_texts_by_subtopic[f"{res.topic}_{res.subtopic}"].append(res.response_text)

    data = []
    total_responses = responses.count()
    for topic, subtopics in topics.items():
        subthemes_list = []
        topic_total_count = 0
        all_topic_responses = []

        for subtopic, count in subtopics.items():
            responses_for_subtopic = response_texts_by_subtopic.get(f"{topic}_{subtopic}", [])
            subthemes_list.append({
                "subtopic": subtopic,
                "count": count,
                "responses": responses_for_subtopic
            })
            topic_total_count += count
            all_topic_responses.extend(responses_for_subtopic)

        data.append({
            "topic": topic,
            "totalCount": topic_total_count,
            "subthemes": subthemes_list,
            "responses": all_topic_responses
        })

    return JsonResponse({"themes": data, "totalResponses": total_responses}, status=200)


# ===== GENERIC CSV UPLOAD ENDPOINT =====
import os
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response as DRFResponse
from .models import UploadedFile

@method_decorator(csrf_exempt, name='dispatch')
class UploadDataView(APIView):
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        file_obj = request.FILES.get('file')
        if not file_obj:
            return DRFResponse({'error': 'No file uploaded.'}, status=400)

        try:
            uploaded_filename = os.path.basename(file_obj.name)  # Ensure clean name

            # Delete all with same filename
            existing_files = UploadedFile.objects.filter(filename=uploaded_filename)
            if existing_files.exists():
                for f in existing_files:
                    if f.file:
                        f.file.delete(save=False)  # Delete from storage
                    f.delete()  # Delete DB record

            # Save new file
            UploadedFile.objects.create(file=file_obj, filename=uploaded_filename)

            return DRFResponse(
                {'message': f'File {uploaded_filename} uploaded/replaced successfully.'},
                status=201
            )

        except Exception as e:
            return DRFResponse({'error': str(e)}, status=500)



# ===== EXPORT RESPONSES TO CSV =====
def export_responses_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="responses.csv"'
    writer = csv.writer(response)
    writer.writerow(['Topic', 'Subtopic', 'Response Text'])
    try:
        for res in AnalyticsResponse.objects.all():
            writer.writerow([res.topic, res.subtopic, res.response_text])
    except Exception as e:
        writer.writerow(["Error exporting data: " + str(e)])
    return response
