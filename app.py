import os
import cloudinary
import cloudinary.uploader
from flask import (Flask, render_template, request,
                   redirect, url_for, session, flash)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

# ── App & config ──────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'afriunite-change-in-prod')

DATABASE_URL = os.environ.get(
    'DATABASE_URL',
    'postgresql://campusmeet_user:YZMh6yvbcg89OCXkgXUr9srqE98BfLUw'
    '@dpg-d7edu917vvec73f66sc0-a.oregon-postgres.render.com/campusmeet'
)
# Render sometimes returns postgres:// — SQLAlchemy needs postgresql://
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ── Cloudinary ────────────────────────────────────────────────────────────────
cloudinary.config(
    cloud_name = os.environ.get('CLOUDINARY_CLOUD_NAME', 'dvridc25b'),
    api_key    = os.environ.get('CLOUDINARY_API_KEY',    '241466664663921'),
    api_secret = os.environ.get('CLOUDINARY_API_SECRET', 'RufZX-pfGjarV8og0NWIFzYHhEw'),
    secure     = True,
)

# ── Models ────────────────────────────────────────────────────────────────────

class User(db.Model):
    __tablename__ = 'au_users'
    id         = db.Column(db.Integer, primary_key=True)
    username   = db.Column(db.String(40),  unique=True, nullable=False)
    password   = db.Column(db.String(256), nullable=False)
    tribe      = db.Column(db.String(60),  default='Unknown')
    country    = db.Column(db.String(60),  default='Africa')
    bio        = db.Column(db.String(300), default='')
    avatar_url = db.Column(db.String(500), default='')
    joined     = db.Column(db.String(30),  default='')

    posts         = db.relationship('Post',         backref='author_obj', lazy=True, cascade='all, delete-orphan')
    sent_messages = db.relationship('Message',      foreign_keys='Message.sender_id',    backref='sender',    lazy=True)
    recv_messages = db.relationship('Message',      foreign_keys='Message.recipient_id', backref='recipient', lazy=True)
    notifications = db.relationship('Notification', backref='owner', lazy=True, cascade='all, delete-orphan')

    def initials(self):
        return self.username[:2].upper()


class Post(db.Model):
    __tablename__ = 'au_posts'
    id         = db.Column(db.Integer, primary_key=True)
    author_id  = db.Column(db.Integer, db.ForeignKey('au_users.id'), nullable=False)
    content    = db.Column(db.String(500), nullable=False)
    image_url  = db.Column(db.String(500), default='')
    tribe      = db.Column(db.String(60),  default='')
    country    = db.Column(db.String(60),  default='')
    timestamp  = db.Column(db.DateTime,    default=datetime.utcnow)
    likes      = db.Column(db.Integer,     default=0)

    liked_by = db.relationship('Like', backref='post', lazy=True, cascade='all, delete-orphan')

    def is_liked_by(self, user_id):
        return Like.query.filter_by(post_id=self.id, user_id=user_id).first() is not None

    def author_username(self):
        return self.author_obj.username

    def author_avatar(self):
        return self.author_obj.avatar_url

    def author_initials(self):
        return self.author_obj.initials()


class Like(db.Model):
    __tablename__ = 'au_likes'
    id      = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('au_posts.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('au_users.id'), nullable=False)
    __table_args__ = (db.UniqueConstraint('post_id', 'user_id'),)


class Message(db.Model):
    __tablename__ = 'au_messages'
    id           = db.Column(db.Integer, primary_key=True)
    sender_id    = db.Column(db.Integer, db.ForeignKey('au_users.id'), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey('au_users.id'), nullable=False)
    text         = db.Column(db.String(1000), nullable=False)
    timestamp    = db.Column(db.DateTime, default=datetime.utcnow)

    def time_str(self):
        return self.timestamp.strftime('%H:%M')


class Notification(db.Model):
    __tablename__ = 'au_notifications'
    id        = db.Column(db.Integer, primary_key=True)
    owner_id  = db.Column(db.Integer, db.ForeignKey('au_users.id'), nullable=False)
    text      = db.Column(db.String(300), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


# ── Helpers ───────────────────────────────────────────────────────────────────

def current_user():
    uid = session.get('user_id')
    if uid:
        return db.session.get(User, uid)
    return None

def push_notif(to_user_id, text):
    n = Notification(owner_id=to_user_id, text=text)
    db.session.add(n)
    db.session.commit()

def upload_image(file_obj, folder='afriunite'):
    try:
        result = cloudinary.uploader.upload(
            file_obj,
            folder=folder,
            transformation=[{'width': 800, 'crop': 'limit', 'quality': 'auto'}]
        )
        return result.get('secure_url', '')
    except Exception:
        return ''

def upload_avatar(file_obj):
    try:
        result = cloudinary.uploader.upload(
            file_obj,
            folder='afriunite/avatars',
            transformation=[{'width': 200, 'height': 200, 'crop': 'fill', 'gravity': 'face', 'quality': 'auto'}]
        )
        return result.get('secure_url', '')
    except Exception:
        return ''

@app.context_processor
def inject_globals():
    u = current_user()
    notif_count = 0
    if u:
        notif_count = Notification.query.filter_by(owner_id=u.id).count()
    return {'me': u, 'notif_count': notif_count}


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return redirect(url_for('home') if current_user() else url_for('login'))


@app.route('/home')
def home():
    me = current_user()
    if not me:
        return redirect(url_for('login'))
    posts = Post.query.order_by(Post.timestamp.desc()).all()
    return render_template('home.html', posts=posts)


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if current_user():
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        tribe    = request.form.get('tribe', '').strip()
        country  = request.form.get('country', '').strip()

        if not username or not password:
            flash('Username and password are required.', 'error')
        elif len(username) < 3:
            flash('Username must be at least 3 characters.', 'error')
        elif User.query.filter_by(username=username).first():
            flash('Username already taken.', 'error')
        else:
            avatar_url = ''
            f = request.files.get('avatar')
            if f and f.filename:
                avatar_url = upload_avatar(f)

            u = User(
                username   = username,
                password   = generate_password_hash(password),
                tribe      = tribe   or 'Unknown',
                country    = country or 'Africa',
                avatar_url = avatar_url,
                joined     = datetime.now().strftime('%B %Y'),
            )
            db.session.add(u)
            db.session.commit()
            session['user_id'] = u.id
            flash('Welcome to AfriUnite! 🌍', 'success')
            return redirect(url_for('home'))
    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        u = User.query.filter_by(username=username).first()
        if u and check_password_hash(u.password, password):
            session['user_id'] = u.id
            return redirect(url_for('home'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/profile/<username>')
def profile(username):
    me = current_user()
    if not me:
        return redirect(url_for('login'))
    u = User.query.filter_by(username=username).first()
    if not u:
        flash('User not found.', 'error')
        return redirect(url_for('home'))
    user_posts = Post.query.filter_by(author_id=u.id)\
                           .order_by(Post.timestamp.desc()).all()
    return render_template('profile.html', profile_user=u, user_posts=user_posts)


@app.route('/edit_profile', methods=['POST'])
def edit_profile():
    me = current_user()
    if not me:
        return redirect(url_for('login'))

    me.bio     = request.form.get('bio', '').strip()
    me.tribe   = request.form.get('tribe', '').strip()   or me.tribe
    me.country = request.form.get('country', '').strip() or me.country

    f = request.files.get('avatar')
    if f and f.filename:
        url = upload_avatar(f)
        if url:
            me.avatar_url = url

    db.session.commit()
    flash('Profile updated.', 'success')
    return redirect(url_for('profile', username=me.username))


@app.route('/newpost', methods=['GET', 'POST'])
def newpost():
    me = current_user()
    if not me:
        return redirect(url_for('login'))
    if request.method == 'POST':
        content = request.form.get('content', '').strip()
        if not content:
            flash('Your echo cannot be empty.', 'error')
        elif len(content) > 500:
            flash('Your echo exceeds 500 characters.', 'error')
        else:
            image_url = ''
            f = request.files.get('image')
            if f and f.filename:
                image_url = upload_image(f)

            p = Post(
                author_id = me.id,
                content   = content,
                image_url = image_url,
                tribe     = me.tribe,
                country   = me.country,
            )
            db.session.add(p)
            db.session.commit()
            flash('Your voice has been echoed! 🌍', 'success')
            return redirect(url_for('home'))
    return render_template('newpost.html')


@app.route('/like/<int:post_id>')
def like(post_id):
    me = current_user()
    if not me:
        return redirect(url_for('login'))
    p = db.session.get(Post, post_id)
    if p:
        existing = Like.query.filter_by(post_id=p.id, user_id=me.id).first()
        if existing:
            db.session.delete(existing)
            p.likes = max(0, p.likes - 1)
        else:
            db.session.add(Like(post_id=p.id, user_id=me.id))
            p.likes += 1
            if p.author_id != me.id:
                push_notif(p.author_id, f"{me.username} liked your echo.")
        db.session.commit()
    return redirect(url_for('home'))


@app.route('/chat', methods=['GET', 'POST'])
@app.route('/chat/<recipient_name>', methods=['GET', 'POST'])
def chat(recipient_name=None):
    me = current_user()
    if not me:
        return redirect(url_for('login'))

    all_users = User.query.filter(User.id != me.id).all()
    recipient = None
    convo     = []

    if recipient_name:
        recipient = User.query.filter_by(username=recipient_name).first()
        if not recipient:
            flash('User not found.', 'error')
            return redirect(url_for('chat'))

        if request.method == 'POST':
            text = request.form.get('message', '').strip()
            if text:
                msg = Message(sender_id=me.id, recipient_id=recipient.id, text=text)
                db.session.add(msg)
                db.session.commit()
                push_notif(recipient.id, f"{me.username} sent you a message.")
            return redirect(url_for('chat', recipient_name=recipient_name))

        convo = Message.query.filter(
            ((Message.sender_id == me.id) & (Message.recipient_id == recipient.id)) |
            ((Message.sender_id == recipient.id) & (Message.recipient_id == me.id))
        ).order_by(Message.timestamp.asc()).all()

    return render_template('chat.html', all_users=all_users,
                           recipient=recipient, convo=convo)


@app.route('/notifications')
def notification():
    me = current_user()
    if not me:
        return redirect(url_for('login'))
    notifs = Notification.query.filter_by(owner_id=me.id)\
                                .order_by(Notification.timestamp.desc()).all()
    Notification.query.filter_by(owner_id=me.id).delete()
    db.session.commit()
    return render_template('notification.html', notifs=notifs)


# ── Init DB on first request ──────────────────────────────────────────────────
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)
