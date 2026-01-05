import random
import string
from django.db import models
from django.utils import timezone


class Room(models.Model):
    """A voting room created by a host"""
    
    STATUS_CHOICES = [
        ('waiting', 'Waiting for participants'),
        ('voting', 'Voting in progress'),
        ('finished', 'Voting finished'),
    ]
    
    pin = models.CharField(max_length=6, unique=True)
    host_name = models.CharField(max_length=50)
    question = models.CharField(max_length=255, blank=True, null=True)
    option_a = models.CharField(max_length=100, blank=True, null=True)
    option_b = models.CharField(max_length=100, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='waiting')
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Room {self.pin} by {self.host_name}"
    
    @classmethod
    def generate_unique_pin(cls):
        """Generate a unique 6-digit PIN"""
        while True:
            pin = ''.join(random.choices(string.digits, k=6))
            if not cls.objects.filter(pin=pin).exists():
                return pin


class Participant(models.Model):
    """A participant who joined a room"""
    
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='participants')
    nickname = models.CharField(max_length=50)
    joined_at = models.DateTimeField(auto_now_add=True)
    has_voted = models.BooleanField(default=False)
    vote_choice = models.CharField(max_length=1, blank=True, null=True)  # 'A' or 'B'
    
    class Meta:
        unique_together = ['room', 'nickname']  # No duplicate nicknames in same room
    
    def __str__(self):
        return f"{self.nickname} in Room {self.room.pin}"