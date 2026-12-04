import { useState, useEffect } from 'react';
import api, { MAPBOX_TOKEN } from '../api';
import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet';
import { Map as MapIcon, Car, Info } from 'lucide-react';
import L from 'leaflet';

// Fix leafet default icon issue in React
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.7.1/dist/images/marker-icon-2x.png',
  iconUrl: 'https://unpkg.com/leaflet@1.7.1/dist/images/marker-icon.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.7.1/dist/images/marker-shadow.png',
});

// Custom Driver Icon
const driverIcon = new L.Icon({
  iconUrl: 'https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-green.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/0.7.7/images/marker-shadow.png',
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41]
});

export default function LiveMap() {
  const [drivers, setDrivers] = useState([]);
  const [loading, setLoading] = useState(true);

  // Colombo center coordinates
  const center = [6.9271, 79.8612];

  useEffect(() => {
    const fetchDrivers = async () => {
      try {
        const res = await api.get('/admin/drivers');
        setDrivers(res.data.drivers.filter(d => d.is_online && d.current_lat && d.current_lon));
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    
    fetchDrivers();
    // Poll every 5 seconds for live movement
    const interval = setInterval(fetchDrivers, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', minHeight: 'calc(100vh - 150px)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <div>
          <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <MapIcon size={28} color="var(--accent-primary)" /> Live Map (God View)
          </h2>
          <p style={{ color: 'var(--text-secondary)', margin: '0.5rem 0 0 0' }}>Real-time location of active online drivers.</p>
        </div>
        <div className="badge badge-success" style={{ fontSize: '1rem', padding: '0.5rem 1rem' }}>
          <Car size={16} style={{ marginRight: '0.5rem' }} />
          {drivers.length} Online Drivers
        </div>
      </div>

      <div className="glass-card" style={{ flex: 1, padding: 0, overflow: 'hidden', borderRadius: 'var(--radius-lg)', position: 'relative' }}>
        {loading && (
          <div style={{ position: 'absolute', inset: 0, zIndex: 1000, background: 'rgba(11, 14, 20, 0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <p>Loading Map...</p>
          </div>
        )}
        <MapContainer center={center} zoom={13} style={{ height: '100%', width: '100%', minHeight: '600px' }}>
          <TileLayer
            url={
              MAPBOX_TOKEN
                ? `https://api.mapbox.com/styles/v1/mapbox/dark-v11/tiles/256/{z}/{x}/{y}@2x?access_token=${MAPBOX_TOKEN}`
                : 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png'
            }
            attribution={
              MAPBOX_TOKEN
                ? '&copy; <a href="https://www.mapbox.com/">Mapbox</a>'
                : '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/">CARTO</a>'
            }
          />
          {drivers.map(driver => (
            <Marker key={driver.id} position={[driver.current_lat, driver.current_lon]} icon={driverIcon}>
              <Popup>
                <div style={{ color: '#000', minWidth: '150px' }}>
                  <h4 style={{ margin: '0 0 0.5rem 0', color: '#3B82F6' }}>{driver.name}</h4>
                  <p style={{ margin: '0 0 0.25rem 0', fontSize: '0.85rem' }}><strong>Vehicle:</strong> {driver.vehicle_type}</p>
                  <p style={{ margin: '0 0 0.25rem 0', fontSize: '0.85rem' }}><strong>Plate:</strong> {driver.vehicle_plate}</p>
                  <p style={{ margin: 0, fontSize: '0.85rem' }}><strong>Phone:</strong> {driver.phone}</p>
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>
      </div>
      
      <div style={{ marginTop: '1rem', padding: '1rem', background: 'rgba(59, 130, 246, 0.1)', border: '1px solid rgba(59, 130, 246, 0.2)', borderRadius: 'var(--radius-md)', display: 'flex', alignItems: 'center', gap: '1rem' }}>
        <Info size={20} color="var(--accent-primary)" />
        <p style={{ margin: 0, fontSize: '0.9rem', color: 'var(--text-secondary)' }}>The map updates automatically every 5 seconds. Only drivers who have toggled "Start Tracking" in their app will appear here.</p>
      </div>
    </div>
  );
}
