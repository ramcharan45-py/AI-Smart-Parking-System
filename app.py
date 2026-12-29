from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
import os, math, random

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ap-smart-parking-demo-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class Location(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    district = db.Column(db.String(80), nullable=False)
    city = db.Column(db.String(80), nullable=False)
    area = db.Column(db.String(120), nullable=False)
    landmark = db.Column(db.String(160), nullable=False)
    parking_name = db.Column(db.String(160), nullable=False)
    capacity = db.Column(db.Integer, default=50)
    demo_data = db.Column(db.Boolean, default=True)
    slots = db.relationship('Slot', backref='location', cascade='all, delete-orphan')

class Slot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    location_id = db.Column(db.Integer, db.ForeignKey('location.id'), nullable=False)
    code = db.Column(db.String(20), nullable=False)
    kind = db.Column(db.String(20), default='CAR')

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    slot_id = db.Column(db.Integer, db.ForeignKey('slot.id'), nullable=False)
    vehicle_no = db.Column(db.String(30), nullable=False)
    vehicle_type = db.Column(db.String(20), default='Car')
    driver_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='CONFIRMED')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    slot = db.relationship('Slot')

EVENTS = {
    'Vijayawada': [('Dasara', 'VERY HIGH')],
    'Tirupati': [('Temple Festival Period', 'HIGH')],
    'Visakhapatnam': [('Tourism Weekend', 'HIGH')],
    'Rajahmundry': [('Riverfront Event', 'MEDIUM')]
}

CITIES = {
    'East Godavari': ['Rajahmundry', 'Kakinada'],
    'NTR': ['Vijayawada'],
    'Guntur': ['Guntur', 'Tenali', 'Narasaraopet'],
    'Visakhapatnam': ['Visakhapatnam'],
    'Tirupati': ['Tirupati'],
    'Sri Potti Sriramulu Nellore': ['Nellore'],
    'Kurnool': ['Kurnool'],
    'YSR Kadapa': ['Kadapa', 'Proddatur'],
    'Anantapur': ['Anantapur'],
    'Eluru': ['Eluru'],
    'Bapatla': ['Ongole'],
    'Srikakulam': ['Srikakulam'],
    'Vizianagaram': ['Vizianagaram'],
    'Krishna': ['Machilipatnam', 'Gudivada'],
    'West Godavari': ['Bhimavaram', 'Tadepalligudem'],
    'Chittoor': ['Chittoor'],
    'Nandyal': ['Nandyal'],
    'Palnadu': ['Narasaraopet'],
    'Amaravati': ['Amaravati']
}

AREAS = {
    'Rajahmundry': [('Godavari Riverfront', 'Pushkar Ghat surroundings'), ('City Centre', 'Commercial zone'), ('Railway Station Area', 'Railway station')],
    'Kakinada': [('Beach Zone', 'Kakinada Beach'), ('Commercial Centre', 'Shopping/commercial zone'), ('Railway Station Area', 'Railway station')],
    'Vijayawada': [('Kanaka Durga Temple Zone', 'Temple surroundings'), ('Prakasam Barrage Area', 'Barrage surroundings'), ('Commercial Centre', 'Shopping/commercial zone'), ('Railway Station Area', 'Railway station')],
    'Visakhapatnam': [('RK Beach Zone', 'RK Beach surroundings'), ('Kailasagiri Area', 'Kailasagiri'), ('Commercial Centre', 'Shopping/commercial zone')],
    'Tirupati': [('Temple Visitor Zone', 'Temple-related visitor area'), ('Railway Station Area', 'Railway station'), ('Central Bus Station Area', 'Bus station'), ('Commercial Centre', 'Shopping/commercial zone')]
}
DEFAULT_AREAS = [('City Centre', 'Commercial/public area'), ('Railway Station Area', 'Railway station surroundings'), ('Bus Station Area', 'Bus station surroundings')]

def prediction(location, when=None):
    when = when or datetime.now()
    base = 0.40
    if when.weekday() >= 5: base += 0.15
    if 11 <= when.hour <= 14: base += 0.10
    if 17 <= when.hour <= 21: base += 0.15
    if location.city in ['Tirupati', 'Vijayawada', 'Visakhapatnam']: base += 0.05
    event = EVENTS.get(location.city, [])
    if event: base += 0.12
    # deterministic demo behavior by location/hour, avoiding random UI changes
    seed = location.id * 31 + when.hour * 7 + when.day
    noise = ((seed % 17) - 8) / 100
    occupancy = max(0.05, min(0.96, base + noise))
    expected = round(location.capacity * occupancy)
    available = max(0, location.capacity - expected)
    demand = 'VERY HIGH' if occupancy >= .80 else 'HIGH' if occupancy >= .62 else 'MEDIUM' if occupancy >= .42 else 'LOW'
    probability = round((1 - occupancy) * 100)
    arrival = '15–30 minutes before peak' if occupancy >= .65 else 'At your selected time'
    return expected, available, demand, probability, arrival

def is_booked(slot_id, start, end):
    return Booking.query.filter(Booking.slot_id == slot_id, Booking.status == 'CONFIRMED', Booking.start < end, Booking.end > start).first() is not None

def init_db():
    db.create_all()
    if Location.query.count(): return
    idx = 1
    for district, cities in CITIES.items():
        for city in cities:
            areas = AREAS.get(city, DEFAULT_AREAS)
            for area, landmark in areas:
                cap = 24 if 'Station' in area else 36
                loc = Location(district=district, city=city, area=area, landmark=landmark, parking_name=f'{city} Smart Parking – {area}', capacity=cap, demo_data=True)
                db.session.add(loc); db.session.flush()
                for n in range(1, cap + 1):
                    db.session.add(Slot(location_id=loc.id, code=f'{chr(64 + ((n-1)//12)+1)}{((n-1)%12)+1:02d}'))
                idx += 1
    db.session.commit()

@app.context_processor
def globals_():
    return {'ap_name': 'Andhra Pradesh', 'now': datetime.now()}

@app.route('/')
def index():
    districts = sorted(CITIES.keys())
    featured = Location.query.order_by(Location.city).limit(8).all()
    return render_template('index.html', districts=districts, featured=featured, events=EVENTS)

@app.route('/locations')
def locations():
    district = request.args.get('district','')
    city = request.args.get('city','')
    q = request.args.get('q','').strip()
    query = Location.query
    if district: query = query.filter_by(district=district)
    if city: query = query.filter_by(city=city)
    if q:
        query = query.filter(db.or_(Location.city.ilike(f'%{q}%'), Location.area.ilike(f'%{q}%'), Location.landmark.ilike(f'%{q}%'), Location.parking_name.ilike(f'%{q}%')))
    locs = query.order_by(Location.city, Location.area).all()
    cities = sorted(set(x.city for x in locs)) if district and not city else sorted(set(CITIES.get(district, [])))
    return render_template('locations.html', locations=locs, districts=sorted(CITIES), cities=cities, district=district, city=city, q=q)

@app.route('/parking/<int:location_id>')
def parking(location_id):
    loc = Location.query.get_or_404(location_id)
    expected, available, demand, prob, arrival = prediction(loc)
    start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    slots = []
    for s in loc.slots:
        booked = is_booked(s.id, start, start + timedelta(hours=2))
        slots.append((s, 'BOOKED' if booked else 'FREE'))
    return render_template('parking.html', location=loc, expected=expected, available=available, demand=demand, probability=prob, arrival=arrival, slots=slots, start=start)

@app.route('/booking/<int:slot_id>', methods=['GET','POST'])
def booking(slot_id):
    slot = Slot.query.get_or_404(slot_id)
    loc = slot.location
    if request.method == 'POST':
        try:
            start = datetime.fromisoformat(request.form['start'])
            hours = max(1, min(12, int(request.form.get('hours',2))))
            end = start + timedelta(hours=hours)
        except Exception:
            flash('Please enter a valid date and time.', 'error'); return redirect(request.url)
        if start < datetime.now() - timedelta(minutes=1):
            flash('Booking time must be in the future.', 'error'); return redirect(request.url)
        if is_booked(slot.id, start, end):
            flash('This slot is already booked for the selected time.', 'error'); return redirect(request.url)
        b = Booking(slot_id=slot.id, vehicle_no=request.form['vehicle_no'].upper(), vehicle_type=request.form.get('vehicle_type','Car'), driver_name=request.form['driver_name'], phone=request.form['phone'], start=start, end=end)
        db.session.add(b); db.session.commit()
        return redirect(url_for('confirmation', booking_id=b.id))
    default = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return render_template('booking.html', slot=slot, location=loc, default=default)

@app.route('/confirmation/<int:booking_id>')
def confirmation(booking_id):
    b = Booking.query.get_or_404(booking_id)
    return render_template('confirmation.html', booking=b)

@app.route('/history')
def history():
    bookings = Booking.query.order_by(Booking.created_at.desc()).all()
    return render_template('history.html', bookings=bookings)

@app.route('/admin', methods=['GET','POST'])
def admin():
    if request.method == 'POST':
        loc = Location(district=request.form['district'], city=request.form['city'], area=request.form['area'], landmark=request.form['landmark'], parking_name=request.form['parking_name'], capacity=int(request.form['capacity']), demo_data=True)
        db.session.add(loc); db.session.flush()
        for n in range(1, loc.capacity+1): db.session.add(Slot(location_id=loc.id, code=f'A{n:02d}'))
        db.session.commit(); flash('Parking area added.', 'success'); return redirect(url_for('admin'))
    return render_template('admin.html', locations=Location.query.order_by(Location.city).all(), districts=sorted(CITIES))

with app.app_context(): init_db()

if __name__ == '__main__':
    app.run(debug=True)
