from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.utils import timezone


class CustomUserManager(BaseUserManager):
    def create_user(self, email, name, password=None, bio=''):
        if not email:
            raise ValueError("The Email field must be set.")
        if not name:
            raise ValueError("The Name field must be set.")
        if not password:
            raise ValueError("The Password field must be set.")

        email = self.normalize_email(email)
        user = self.model(email=email, name=name, bio=bio)
        user.password = password
        user.save(using=self._db)
        return user

    def create_superuser(self, email, name, password=None, bio=''):
        user = self.create_user(email, name, password, bio)
        user.is_staff = True
        user.is_superuser = True
        user.save(using=self._db)
        return user

    def findByEmail(self, email):
        try:
            return self.get(email=email)
        except self.model.DoesNotExist:
            return None


class User(AbstractBaseUser):
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=128)
    bio = models.TextField(default='', blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def set_password(self, raw_password):
        self.password = raw_password

    def check_password(self, raw_password):
        return self.password == raw_password

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    objects = CustomUserManager()

    def __str__(self):
        return self.email

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name

    def has_perm(self, perm, obj=None):
        return self.is_staff

    def has_module_perms(self, app_label):
        return self.is_staff

    def toPublicProfile(self):
        user_object = {
            '_id': str(self.id),
            'name': self.name,
            'email': self.email,
            'bio': self.bio,
            'createdAt': self.created_at.isoformat() if self.created_at else None,
            'updatedAt': self.updated_at.isoformat() if self.updated_at else None
        }
        return user_object


class Post(models.Model):
    CATEGORY_CHOICES = [
        ('Technology', 'Technology'),
        ('Lifestyle', 'Lifestyle'),
        ('Travel', 'Travel'),
        ('Food', 'Food'),
        ('Business', 'Business'),
        ('Health', 'Health'),
        ('Education', 'Education'),
        ('Entertainment', 'Entertainment'),
    ]

    title = models.CharField(max_length=200)
    content = models.TextField()
    excerpt = models.CharField(max_length=500, blank=True)
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='posts')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    tags = models.JSONField(default=list, blank=True)
    readTime = models.IntegerField(default=5)
    published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    @classmethod
    def findAll(cls):
        return cls.objects.filter(published=True).select_related('author').order_by('-created_at')

    @classmethod
    def findByAuthor(cls, author_id):
        return cls.objects.filter(author_id=author_id).select_related('author').order_by('-created_at')

    @classmethod
    def findByCategory(cls, category):
        return cls.objects.filter(category=category, published=True).select_related('author').order_by('-created_at')

    def to_dict(self):
        """Convert post to dictionary format"""
        return {
            '_id': str(self.id),
            'title': self.title,
            'content': self.content,
            'excerpt': self.excerpt,
            'author': self.author.toPublicProfile(),
            'category': self.category,
            'tags': self.tags,
            'readTime': self.readTime,
            'published': self.published,
            'createdAt': self.created_at.isoformat() if self.created_at else None,
            'updatedAt': self.updated_at.isoformat() if self.updated_at else None
        }
