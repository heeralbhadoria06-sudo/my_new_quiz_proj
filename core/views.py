import csv
from io import TextIOWrapper
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count
from .models import Category, Quiz, Question, Option, Attempt, Answer

# --- DAY 9: USER MANAGEMENT VIEWS ---

@staff_member_required
def admin_manage_users(request):
    users = User.objects.all().order_by('-date_joined')
    return render(request, 'core/admin_users.html', {'users': users})

@staff_member_required
def admin_add_user(request):
    if request.method == 'POST':
        u = request.POST.get('username')
        e = request.POST.get('email')
        p = request.POST.get('password')
        if User.objects.filter(username=u).exists():
            messages.error(request, "Username already exists.")
        else:
            User.objects.create_user(username=u, email=e, password=p)
            messages.success(request, f"User {u} created successfully.")
            return redirect('admin_manage_users')
    return render(request, 'core/admin_add_user.html')

@staff_member_required
def edit_user(request, user_id):
    user = get_object_or_404(User, id=user_id)
    if request.method == 'POST':
        user.username = request.POST.get('username')
        user.email = request.POST.get('email')
        password = request.POST.get('password')
        if password:
            user.set_password(password)
        user.save()
        messages.success(request, "User updated successfully.")
        return redirect('admin_manage_users')
    return render(request, 'core/admin_edit_user.html', {'user': user})

@staff_member_required
def delete_user(request, user_id):
    if request.user.id == user_id:
        messages.error(request, "You cannot delete yourself!")
    else:
        user = get_object_or_404(User, id=user_id)
        user.delete()
        messages.success(request, "User deleted.")
    return redirect('admin_manage_users')

@staff_member_required
def upload_users_csv(request):
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        if not csv_file.name.endswith('.csv'):
            messages.error(request, "Please upload a CSV file.")
            return redirect('upload_users_csv')
            
        file_data = TextIOWrapper(csv_file.file, encoding='utf-8')
        reader = csv.DictReader(file_data)
        
        count = 0
        for row in reader:
            username = row.get('username')
            email = row.get('email')
            password = row.get('password')
            if username and not User.objects.filter(username=username).exists():
                User.objects.create_user(username=username, email=email, password=password)
                count += 1
        
        messages.success(request, f"Successfully uploaded {count} users.")
        return redirect('admin_manage_users')
    return render(request, 'core/admin_upload_users.html')

# --- PREVIOUS VIEWS (ADMIN DASHBOARD, HOME, QUIZ ENGINE, AUTH) ---

@staff_member_required
def admin_dashboard(request):
    context = {
        'total_users': User.objects.count(),
        'total_quizzes': Quiz.objects.count(),
        'total_attempts': Attempt.objects.count(),
        'top_quizzes': Quiz.objects.annotate(attempts_count=Count('attempt')).order_by('-attempts_count')[:5],
    }
    return render(request, 'core/admin_dashboard.html', context)

def home(request):
    categories = Category.objects.all()
    return render(request, 'core/home.html', {'categories': categories})

def category_quizzes(request, category_id):
    category = get_object_or_404(Category, id=category_id)
    quizzes = Quiz.objects.filter(category=category)
    return render(request, 'core/quizzes_by_category.html', {'quizzes': quizzes, 'category': category})

@login_required
def start_quiz(request, quiz_id):
    request.session['quiz_id'] = quiz_id
    request.session['question_index'] = 0
    request.session['score'] = 0
    request.session['answers'] = {}
    return redirect('attempt_quiz')

@login_required
def attempt_quiz(request):
    quiz_id = request.session.get('quiz_id')
    if not quiz_id: return redirect('home')
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    questions = quiz.question_set.all()
    index = request.session.get('question_index', 0)
    if index >= len(questions): return redirect('quiz_result')
    current_q = questions[index]
    if request.method == 'POST':
        option_id = request.POST.get('option')
        if option_id:
            opt = Option.objects.get(id=option_id)
            ans_data = request.session.get('answers', {})
            ans_data[str(current_q.id)] = opt.id
            request.session['answers'] = ans_data
            if opt.is_correct: request.session['score'] += 1
        request.session['question_index'] += 1
        return redirect('attempt_quiz')
    return render(request, 'core/quiz_attempt.html', {'question': current_q, 'options': current_q.options.all(), 'question_number': index + 1, 'total_questions': len(questions)})

@login_required
def quiz_result(request):
    score = request.session.get('score', 0)
    quiz_id = request.session.get('quiz_id')
    ans_data = request.session.get('answers', {})
    if not quiz_id: return redirect('home')
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    attempt = Attempt.objects.create(user=request.user, quiz=quiz, score=score, total=quiz.question_set.count())
    for qid, oid in ans_data.items():
        Answer.objects.create(attempt=attempt, question=Question.objects.get(pk=qid), selected_option=Option.objects.get(pk=oid))
    for key in ['score', 'quiz_id', 'question_index', 'answers']: request.session.pop(key, None)
    return render(request, 'core/quiz_result.html', {'score': score, 'total_questions': attempt.total, 'quiz': quiz})

@login_required
def my_attempts(request):
    attempts = Attempt.objects.filter(user=request.user).order_by('-completed_at')
    return render(request, 'core/my_attempts.html', {'attempts': attempts})

def register(request):
    if request.method == 'POST':
        u, e, p, c = request.POST.get('username'), request.POST.get('email'), request.POST.get('password'), request.POST.get('confirm_password')
        if p != c: messages.error(request, "Passwords do not match."); return redirect('register')
        if User.objects.filter(username=u).exists(): messages.error(request, "Username exists."); return redirect('register')
        User.objects.create_user(username=u, email=e, password=p)
        messages.success(request, "Account created!"); return redirect('login')
    return render(request, 'core/register.html')

def login_view(request):
    if request.method == 'POST':
        u, p = request.POST.get('username'), request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user: login(request, user); return redirect('home')
        messages.error(request, "Invalid credentials.")
    return render(request, 'core/login.html')

@login_required
def logout_view(request):
    logout(request); return redirect('login')