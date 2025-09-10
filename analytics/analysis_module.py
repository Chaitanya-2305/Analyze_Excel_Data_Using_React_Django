import pandas as pd
from collections import defaultdict
from rest_framework.response import Response as DRFResponse
from rest_framework import status
from django.db import transaction

# Assuming your model is defined in the analytics/models.py file
from .models import AnalyticsResponse 

def analyze_theme_csv(file_path_or_filelike):
    """
    Analyzes an uploaded CSV/Excel file, extracts themes and responses,
    and stores them in the AnalyticsResponse model.
    
    Args:
        file_path_or_filelike: A file-like object or a pandas DataFrame.
        
    Returns:
        A DRFResponse containing the structured theme data or an error message.
    """
    try:
        if isinstance(file_path_or_filelike, pd.DataFrame):
            df = file_path_or_filelike
        else:
            # Handle different file types
            if file_path_or_filelike.name.endswith('.csv'):
                df = pd.read_csv(file_path_or_filelike)
            elif file_path_or_filelike.name.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(file_path_or_filelike)
            else:
                return DRFResponse({'error': 'Unsupported file format. Please upload a .csv, .xls, or .xlsx file.'}, status=status.HTTP_400_BAD_REQUEST)

        # Normalize column names to lowercase
        df.columns = [c.strip().lower() for c in df.columns]

        # Define aliases for columns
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
            return DRFResponse({'error': 'Required columns not found (e.g., "topic", "subtopic", "response text").'}, status=status.HTTP_400_BAD_REQUEST)

        # Dictionaries to store data
        topics = defaultdict(lambda: defaultdict(int))
        response_texts_by_subtopic = defaultdict(lambda: defaultdict(list))
        all_responses_to_save = []

        for _, row in df.iterrows():
            topic = str(row.get(topic_col) or '').strip()
            subtopic = str(row.get(subtopic_col) or '').strip()
            response_text = str(row.get(response_col) or '').strip()

            # Ensure all three fields are present for a valid entry
            if topic and subtopic and response_text:
                topics[topic][subtopic] += 1
                response_texts_by_subtopic[topic][subtopic].append(response_text)
                all_responses_to_save.append({
                    'topic': topic,
                    'subtopic': subtopic,
                    'response_text': response_text
                })

        # --- Data persistence using a bulk creation within a transaction ---
        try:
            with transaction.atomic():
                # Clear all previous data to ensure the database reflects the latest upload
                AnalyticsResponse.objects.all().delete()
                
                # Create a list of model instances for bulk insertion
                responses_to_create = [
                    AnalyticsResponse(
                        topic=res['topic'],
                        subtopic=res['subtopic'],
                        response_text=res['response_text']
                    ) for res in all_responses_to_save
                ]
                
                # Perform a single, fast database insert operation
                saved_responses = AnalyticsResponse.objects.bulk_create(responses_to_create)
                print(f"Successfully saved {len(saved_responses)} responses.")

        except Exception as db_e:
            return DRFResponse({'error': f"Database error during saving: {str(db_e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        # --- End of data persistence logic ---

        # Re-construct the data for the API response
        data = []
        total_responses = 0
        for topic, subtopics in topics.items():
            subthemes = []
            topic_total_count = 0
            all_responses_for_topic = []
            for k, v in subtopics.items():
                subtheme_responses = response_texts_by_subtopic[topic][k]
                subthemes.append({
                    "subtopic": k,
                    "count": v,
                    "responses": subtheme_responses
                })
                topic_total_count += v
                all_responses_for_topic.extend(subtheme_responses)
            
            data.append({
                "topic": topic,
                "totalCount": topic_total_count,
                "subthemes": subthemes,
                "responses": all_responses_for_topic
            })
            total_responses += topic_total_count

        return DRFResponse({
            "themes": data,
            "totalResponses": total_responses
        })

    except Exception as e:
        print(f"Unhandled error in analyze_theme_csv: {e}")
        return DRFResponse({'error': f"Processing error: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)