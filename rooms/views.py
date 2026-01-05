from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponseBadRequest
from .models import Room, Participant


def home(request):
    """Home page - create or join a room"""
    return render(request, 'rooms/home.html')


def create_room(request):
    """Handle room creation"""
    if request.method == 'POST':
        host_name = request.POST.get('host_name', '').strip()
        
        if not host_name:
            return HttpResponseBadRequest("Host name is required")
        
        # Create room with unique PIN
        room = Room.objects.create(
            pin=Room.generate_unique_pin(),
            host_name=host_name
        )
        
        # Redirect host to their room
        return redirect('host_room', pin=room.pin)
    
    return redirect('home')


def join_room(request):
    """Handle joining a room"""
    if request.method == 'POST':
        pin = request.POST.get('pin', '').strip()
        nickname = request.POST.get('nickname', '').strip()
        
        if not pin or not nickname:
            return HttpResponseBadRequest("PIN and nickname are required")
        
        # Find the room
        room = get_object_or_404(Room, pin=pin)
        
        # Check if nickname already taken in this room
        if room.participants.filter(nickname=nickname).exists():
            return render(request, 'rooms/home.html', {
                'error': 'Nickname already taken in this room',
                'pin': pin
            })
        
        # Create participant
        participant = Participant.objects.create(
            room=room,
            nickname=nickname
        )
        
        # Redirect to participant view
        return redirect('participant_room', pin=room.pin, nickname=nickname)
    
    return redirect('home')


def host_room(request, pin):
    """Host's view of the room"""
    room = get_object_or_404(Room, pin=pin)
    participants = room.participants.all()
    
    return render(request, 'rooms/host.html', {
        'room': room,
        'participants': participants
    })


def participant_room(request, pin, nickname):
    """Participant's view of the room"""
    room = get_object_or_404(Room, pin=pin)
    participant = get_object_or_404(Participant, room=room, nickname=nickname)
    
    return render(request, 'rooms/participant.html', {
        'room': room,
        'participant': participant
    })