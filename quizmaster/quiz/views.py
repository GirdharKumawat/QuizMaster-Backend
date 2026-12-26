from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from .serializers import QuizCreateSerializer, QuizSessionSerializer, PlayerQuestionSerializer
from .services import QuizService
from .ai_client import QuizAIClient
from accounts.authentication import CookieJWTAuthentication
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)


def _broadcast_session_event(session_id, event):
    try:
        channel_layer = get_channel_layer()
        if channel_layer is None:
            logger.warning("Channel layer is None; skipped event %s for session %s", event.get("type"), session_id)
            return
        async_to_sync(channel_layer.group_send)(f"quiz_{session_id}", event)
    except Exception:
        logger.exception("Failed to broadcast WS event %s for session %s", event.get("type"), session_id)

# Quiz Views 
class QuizView(APIView):
    """url: /api/quizess/ or /api/quizess/<session_id>/"""
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]
    def post(self, request):
    # 1. Validate Input  
        input_serializer = QuizCreateSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # 2. Service Logic
        user_id = request.user.get("_id")
        created_quiz_data = QuizService.create_quiz(
            user_id=user_id, 
            quiz_data=input_serializer.validated_data
        )
        
        # 3. Prepare Response
        response_serializer = QuizSessionSerializer(created_quiz_data)
        
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    def get(self, request, session_id=None):
        """
        GET /quizzes/ - Returns all quizzes created by and enrolled by user.
        GET /quizzes/<session_id>/ - Returns detailed information about a specific quiz session.
        """
        try:
            if session_id:
                # Get specific quiz details
                quiz_data = QuizService.get_quiz_details(session_id)
                response_data = QuizSessionSerializer(quiz_data).data
            else:
                # Get all quizzes created by user and enrolled by user
                user_id = request.user.get("_id")
                hosted_data = QuizService.get_hosted_sessions(user_id)
                enrolled_data = QuizService.get_enrolled_sessions(user_id)
                response_data = {
                    "hosted_quizzes": QuizSessionSerializer(hosted_data, many=True).data,
                    "enrolled_quizzes": QuizSessionSerializer(enrolled_data, many=True).data
                }
            
            return Response(response_data, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"message": str(e)}, status=status.HTTP_404_NOT_FOUND)

# view to generate questions using AI for a quiz session (host only)
class QuestionGenerationView(APIView):
    """POST /quizzes/generate-question/ - Generate questions using AI (host only)"""
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        print("Received question generation request with data:", request.data)
        topic = request.data.get("topic")
        focus = request.data.get("focus", "general concepts")
        difficulty = request.data.get("difficulty", "medium")
        count = request.data.get("count", 5)

        ai_client = QuizAIClient()
        try:
            generated_questions = ai_client.generate_questions(
                topic=topic,
                focus=focus,
                difficulty=difficulty,
                count=count
            )
            return Response({"generated_questions": generated_questions}, status=status.HTTP_200_OK) 
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except PermissionError as e:
            return Response({"error": str(e)}, status=status.HTTP_403_FORBIDDEN)



class HostActionsView(APIView):
    """ 
    Host actions for quiz management.
    POST /quizzes/<session_id>/start/ - Start the quiz
    POST /quizzes/<session_id>/end/ - End the quiz
    """
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def post(self, request, session_id, action):
        host_id = request.user.get("_id")
        
        try:
            if action == "start":
                result = QuizService.start_quiz(session_id, host_id)
                _broadcast_session_event(session_id, {'type': 'quiz_started'})
                return Response(result, status=status.HTTP_200_OK)
            
            elif action == "end":
                result = QuizService.end_quiz(session_id, host_id)
                _broadcast_session_event(session_id, {'type': 'quiz_ended', 'session_id': session_id})
            
                return Response(result, status=status.HTTP_200_OK)
            
            else:
                return Response({"error": "Invalid action"}, status=status.HTTP_400_BAD_REQUEST)
        
        except (PermissionError, ValueError) as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
                

class ParticipantActionsView(APIView):
    """
    Participant actions for quiz gameplay.
    
    POST /quizzes/join/<join_code>/ - Join the quiz session (requires 6-char join code)
    
    POST /quizzes/<session_id>/begin/ - Start quiz timer for participant
    POST /quizzes/<session_id>/complete/ - Mark participant as completed
    """
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def post(self, request, action, session_id=None, join_code=None):
        user_id = request.user.get("_id")
        username = request.user.get("username")
        
        try:
            if action == "join":
                if not join_code:
                    return Response({"error": "join_code is required."}, status=status.HTTP_400_BAD_REQUEST)

                joined_session_data = QuizService.join_session(join_code, user_id, username)
                resolved_session_id = joined_session_data.get("session_id")
                _broadcast_session_event(
                    resolved_session_id,
                    {
                        'type': 'participant_joined',
                        'user_id': user_id,
                        'name': username,
                        'score': 0,
                        'status': 'lobby',
                        'start_time': None
                    }
                )
                return Response(QuizSessionSerializer(joined_session_data).data, status=status.HTTP_200_OK)
            
            elif action == "start":
                start_time = datetime.now()
                result = QuizService.start_quiz_for_participant(session_id, user_id, start_time)
                _broadcast_session_event(
                    session_id,
                    {
                        'type': 'update_participant_status',
                        'user_id': user_id,
                        'status': 'active',
                        'quiz_start_time': start_time.isoformat()
                    }
                )
                return Response(result, status=status.HTTP_200_OK)
            
            elif action == "mark_completed":
                result = QuizService.mark_participant_completed(session_id, user_id)
                _broadcast_session_event(
                    session_id,
                    {
                        'type': 'update_participant_status',
                        'user_id': user_id,
                        'status': 'completed'
                    }
                )
                return Response(result, status=status.HTTP_200_OK)
            
            else:
                return Response({"error": "Invalid action"}, status=status.HTTP_400_BAD_REQUEST)
        
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except PermissionError as e:
            return Response({"error": str(e)}, status=status.HTTP_403_FORBIDDEN)
    

class QuestionPaperView(APIView):
    """
    Question paper and answer submission.
    GET /quizzes/<session_id>/questions/ - Get quiz questions (answers stripped)
    POST /quizzes/<session_id>/submit/ - Submit an answer
    """
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def get(self, request, session_id):
        """Get question paper for participant (answers stripped for security)"""
        user_id = request.user.get("_id")
        try:
            data = QuizService.get_question_paper(session_id, user_id)
            safe_questions = PlayerQuestionSerializer(data["questions"], many=True).data
            return Response({
                "questions": safe_questions,
                "current_question_index": data["current_question_index"],
                "start_time": data["start_time"]
            }, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    
    def post(self, request, session_id):
        """Submit an answer for a question"""
        user_id = request.user.get("_id")
        question_index = request.data.get("question_index")
        selected_option = request.data.get("selected_option")
        

        try:
            result = QuizService.submit_answer(
                user_id, session_id, int(question_index), selected_option
            )
            
            # SOCKET TRIGGER: Only if score changed
            if result['points'] > 0:
                progress = QuizService.get_user_progress(session_id, user_id)
                _broadcast_session_event(
                    session_id,
                    {
                        'type': 'update_participant_score',
                        'user_id': user_id,
                        'score': progress['current_score']
                    }
                )

            return Response(result, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


# view to get correct answer for revirew purposes by the participant alonge with thire selected option
class ReviewAnswersView(APIView):
    """GET /quizzes/<session_id>/review/ - Get correct answers and participant's selections"""
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def get(self, request, session_id):
        user_id = request.user.get("_id")
        try:
            review_data = QuizService.get_review_answers(session_id, user_id)
            return Response(review_data, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


# DANGER: Dev-only route. Protected by DEBUG check.
class TruncateCollectionsView(APIView):
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        from django.conf import settings
        if not settings.DEBUG:
            return Response({"error": "Not allowed in production."}, status=status.HTTP_403_FORBIDDEN)
        try:
            QuizService.truncate_collections()
            return Response({"message": "Collections truncated successfully."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
