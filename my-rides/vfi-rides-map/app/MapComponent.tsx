'use client'
import { MapContainer, TileLayer, Marker, useMapEvents, useMap } from 'react-leaflet'
import { useState, useEffect } from 'react'
import L from 'leaflet'
import { MAPBOX_TOKEN } from './config'

const customIcon = new L.Icon({
  iconUrl: 'https://cdn-icons-png.flaticon.com/512/684/684908.png',
  iconSize: [38, 38],
  iconAnchor: [19, 38],
})

function ChangeView({ center, zoom }: { center: [number, number]; zoom: number }) {
  const map = useMap()
  map.flyTo(center, zoom)
  return null
}

export default function MapComponent({
  onLocationSelect,
  searchedLocation,
}: {
  onLocationSelect: (lat: number, lng: number) => void
  searchedLocation?: { lat: number; lng: number } | null
}) {
  const [position, setPosition] = useState<{ lat: number; lng: number } | null>(null)

  useEffect(() => {
    if (searchedLocation) {
      setPosition(searchedLocation)
      onLocationSelect(searchedLocation.lat, searchedLocation.lng)
    }
  }, [searchedLocation])

  const LocationMarker = () => {
    useMapEvents({
      click(e) {
        setPosition(e.latlng)
        onLocationSelect(e.latlng.lat, e.latlng.lng)
      },
    })
    return position === null ? null : <Marker position={position} icon={customIcon} />
  }

  const tileUrl = MAPBOX_TOKEN
    ? `https://api.mapbox.com/styles/v1/mapbox/streets-v12/tiles/256/{z}/{x}/{y}@2x?access_token=${MAPBOX_TOKEN}`
    : 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'

  const tileAttribution = MAPBOX_TOKEN
    ? '&copy; <a href="https://www.mapbox.com/">Mapbox</a>'
    : '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

  return (
    <MapContainer center={[6.9271, 79.8612]} zoom={13} style={{ height: '100%', width: '100%' }} zoomControl={false}>
      {searchedLocation && <ChangeView center={[searchedLocation.lat, searchedLocation.lng]} zoom={16} />}
      <TileLayer url={tileUrl} attribution={tileAttribution} />
      <LocationMarker />
    </MapContainer>
  )
}
