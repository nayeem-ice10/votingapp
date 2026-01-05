import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Room, Participant


class RoomConsumer(AsyncWebsocketConsumer):
    """
    WebSocket consumer for real-time voting room.
    
    Handles:
    - Connection/disconnection with role identification
    - Join/leave notifications
    - Voting flow (start vote, submit vote, results)
    """
    
    async def connect(self):
        """Handle new WebSocket connection"""
        
        self.room_pin = self.scope['url_route']['kwargs']['pin']
        self.room_group_name = f'room_{self.room_pin}'
        
        # Parse query parameters
        query_string = self.scope.get('query_string', b'').decode()
        self.params = self.parse_query_string(query_string)
        
        self.role = self.params.get('role', 'unknown')
        self.nickname = self.params.get('nickname', 'Anonymous')
        
        # Verify room exists
        self.room = await self.get_room(self.room_pin)
        
        if not self.room:
            await self.close()
            return
        
        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        print(f"[{self.room_pin}] {self.role} '{self.nickname}' connected")
        
        # Notify others if participant
        if self.role == 'participant':
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'participant_joined',
                    'nickname': self.nickname
                }
            )
        
        # Send current room state to new connection
        await self.send_room_state()
    
    async def disconnect(self, close_code):
        """Handle WebSocket disconnection"""
        
        print(f"[{self.room_pin}] {self.role} '{self.nickname}' disconnected")
        
        if self.role == 'participant':
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'participant_left',
                    'nickname': self.nickname
                }
            )
        
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
    
    async def receive(self, text_data):
        """Handle incoming WebSocket messages"""
        
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return
        
        message_type = data.get('type')
        
        print(f"[{self.room_pin}] {self.role} sent: {data}")
        
        # Route to handlers
        handlers = {
            'start_vote': self.handle_start_vote,
            'submit_vote': self.handle_submit_vote,
            'end_vote': self.handle_end_vote,
            'reset_room': self.handle_reset_room,
        }
        
        handler = handlers.get(message_type)
        if handler:
            await handler(data)
    
    # ===== Message Handlers =====
    
    async def handle_start_vote(self, data):
        """Host starts a new vote"""
        
        if self.role != 'host':
            return  # Only host can start vote
        
        question = data.get('question', '')
        option_a = data.get('option_a', 'Option A')
        option_b = data.get('option_b', 'Option B')
        
        # Update room in database
        await self.update_room_question(question, option_a, option_b)
        
        # Reset all participant votes
        await self.reset_all_votes()
        
        # Broadcast to all
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'vote_started',
                'question': question,
                'option_a': option_a,
                'option_b': option_b
            }
        )
    
    async def handle_submit_vote(self, data):
        """Participant submits their vote"""
        
        if self.role != 'participant':
            return  # Only participants can vote
        
        choice = data.get('choice')  # 'A' or 'B'
        
        if choice not in ['A', 'B']:
            return
        
        # Save vote to database
        already_voted = await self.save_vote(self.nickname, choice)
        
        if already_voted:
            return  # Don't count duplicate votes
        
        # Get updated vote counts
        vote_counts = await self.get_vote_counts()
        
        # Broadcast updated results to all
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'vote_update',
                'votes_a': vote_counts['A'],
                'votes_b': vote_counts['B'],
                'voter': self.nickname
            }
        )
    
    async def handle_end_vote(self, data):
        """Host ends the voting"""
        
        if self.role != 'host':
            return
        
        # Update room status
        await self.set_room_status('finished')
        
        # Get final results
        vote_counts = await self.get_vote_counts()
        
        # Broadcast final results
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'vote_ended',
                'votes_a': vote_counts['A'],
                'votes_b': vote_counts['B']
            }
        )
    
    async def handle_reset_room(self, data):
        """Host resets the room for a new vote"""
        
        if self.role != 'host':
            return
        
        # Reset room
        await self.reset_room()
        
        # Broadcast reset
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'room_reset'
            }
        )
    
    # ===== Broadcast Handlers =====
    
    async def participant_joined(self, event):
        """Broadcast: participant joined"""
        await self.send(text_data=json.dumps({
            'type': 'participant_joined',
            'nickname': event['nickname']
        }))
    
    async def participant_left(self, event):
        """Broadcast: participant left"""
        await self.send(text_data=json.dumps({
            'type': 'participant_left',
            'nickname': event['nickname']
        }))
    
    async def vote_started(self, event):
        """Broadcast: voting has started"""
        await self.send(text_data=json.dumps({
            'type': 'vote_started',
            'question': event['question'],
            'option_a': event['option_a'],
            'option_b': event['option_b']
        }))
    
    async def vote_update(self, event):
        """Broadcast: vote counts updated"""
        await self.send(text_data=json.dumps({
            'type': 'vote_update',
            'votes_a': event['votes_a'],
            'votes_b': event['votes_b'],
            'voter': event['voter']
        }))
    
    async def vote_ended(self, event):
        """Broadcast: voting has ended"""
        await self.send(text_data=json.dumps({
            'type': 'vote_ended',
            'votes_a': event['votes_a'],
            'votes_b': event['votes_b']
        }))
    
    async def room_reset(self, event):
        """Broadcast: room has been reset"""
        await self.send(text_data=json.dumps({
            'type': 'room_reset'
        }))
    
    # ===== Helper Methods =====
    
    async def send_room_state(self):
        """Send current room state to the connected client"""
        
        participants = await self.get_participants()
        room_data = await self.get_room_data()
        vote_counts = await self.get_vote_counts()
        my_vote = await self.get_my_vote() if self.role == 'participant' else None
        
        await self.send(text_data=json.dumps({
            'type': 'room_state',
            'participants': participants,
            'room': room_data,
            'votes_a': vote_counts['A'],
            'votes_b': vote_counts['B'],
            'my_vote': my_vote
        }))
    
    def parse_query_string(self, query_string):
        """Parse query string into dictionary"""
        params = {}
        if query_string:
            from urllib.parse import unquote
            pairs = query_string.split('&')
            for pair in pairs:
                if '=' in pair:
                    key, value = pair.split('=', 1)
                    params[key] = unquote(value)
        return params
    
    # ===== Database Operations =====
    
    @database_sync_to_async
    def get_room(self, pin):
        try:
            return Room.objects.get(pin=pin)
        except Room.DoesNotExist:
            return None
    
    @database_sync_to_async
    def get_room_data(self):
        room = Room.objects.get(pin=self.room_pin)
        return {
            'status': room.status,
            'question': room.question,
            'option_a': room.option_a,
            'option_b': room.option_b,
            'host_name': room.host_name
        }
    
    @database_sync_to_async
    def get_participants(self):
        participants = Participant.objects.filter(
            room__pin=self.room_pin
        ).values_list('nickname', flat=True)
        return list(participants)
    
    @database_sync_to_async
    def update_room_question(self, question, option_a, option_b):
        Room.objects.filter(pin=self.room_pin).update(
            question=question,
            option_a=option_a,
            option_b=option_b,
            status='voting'
        )
    
    @database_sync_to_async
    def reset_all_votes(self):
        Participant.objects.filter(room__pin=self.room_pin).update(
            has_voted=False,
            vote_choice=None
        )
    
    @database_sync_to_async
    def save_vote(self, nickname, choice):
        """Save vote. Returns True if already voted."""
        try:
            participant = Participant.objects.get(
                room__pin=self.room_pin,
                nickname=nickname
            )
            
            if participant.has_voted:
                return True  # Already voted
            
            participant.has_voted = True
            participant.vote_choice = choice
            participant.save()
            
            return False
        except Participant.DoesNotExist:
            return True
    
    @database_sync_to_async
    def get_vote_counts(self):
        participants = Participant.objects.filter(room__pin=self.room_pin)
        
        votes_a = participants.filter(vote_choice='A').count()
        votes_b = participants.filter(vote_choice='B').count()
        
        return {'A': votes_a, 'B': votes_b}
    
    @database_sync_to_async
    def get_my_vote(self):
        try:
            participant = Participant.objects.get(
                room__pin=self.room_pin,
                nickname=self.nickname
            )
            return participant.vote_choice
        except Participant.DoesNotExist:
            return None
    
    @database_sync_to_async
    def set_room_status(self, status):
        Room.objects.filter(pin=self.room_pin).update(status=status)
    
    @database_sync_to_async
    def reset_room(self):
        Room.objects.filter(pin=self.room_pin).update(
            status='waiting',
            question=None,
            option_a=None,
            option_b=None
        )
        Participant.objects.filter(room__pin=self.room_pin).update(
            has_voted=False,
            vote_choice=None
        )