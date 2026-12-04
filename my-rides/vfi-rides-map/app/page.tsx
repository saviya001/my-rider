'use client'
import dynamic from 'next/dynamic'
import { useState, useEffect } from 'react'
import { Search } from 'lucide-react'
import { GEOCODER_URL } from './config'

const MapComponent = dynamic(() => import('./MapComponent'), { ssr: false })

export default function Home() {
  const [selectedLoc, setSelectedLoc] = useState<{ lat: number; lng: number } | null>(null)
  const [searchedLocation, setSearchedLocation] = useState<{ lat: number; lng: number } | null>(null)
  const [webApp, setWebApp] = useState<any>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<any[]>([])
  const [isSearching, setIsSearching] = useState(false)

  useEffect(() => {
    import('@twa-dev/sdk').then((sdk) => {
      sdk.default.ready()
      setWebApp(sdk.default)
    })
  }, [])

  const handleConfirm = () => {
    if (selectedLoc && webApp) {
      webApp.sendData(JSON.stringify(selectedLoc))
      webApp.close()
    } else if (selectedLoc && !webApp) {
      alert(`Location Selected: Lat ${selectedLoc.lat}, Lng ${selectedLoc.lng}`)
    }
  }

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!searchQuery.trim()) return

    setIsSearching(true)
    try {
      const res = await fetch(
        `${GEOCODER_URL}/api/?q=${encodeURIComponent(searchQuery)}&lat=6.9271&lon=79.8612&limit=5`
      )
      const data = await res.json()
      if (data.features) {
        setSearchResults(data.features)
      }
    } catch (error) {
      console.error('Search error:', error)
    } finally {
      setIsSearching(false)
    }
  }

  const selectSearchResult = (result: any) => {
    const lng = result.geometry.coordinates[0]
    const lat = result.geometry.coordinates[1]

    setSearchedLocation({ lat, lng })
    setSearchQuery(result.properties.name || result.properties.street || 'Location')
    setSearchResults([])
  }

  return (
    <div className="h-screen w-screen flex flex-col relative overflow-hidden">
      <div className="absolute top-4 left-4 right-4 z-[1000]">
        <form onSubmit={handleSearch} className="relative flex items-center bg-white rounded-xl shadow-lg overflow-hidden">
          <input
            type="text"
            placeholder="Search location (e.g. Malabe)..."
            className="w-full px-4 py-3 text-black outline-none"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          <button type="submit" disabled={isSearching} className="p-3 text-gray-500 hover:text-black">
            <Search size={20} />
          </button>
        </form>

        {searchResults.length > 0 && (
          <div className="mt-2 bg-white rounded-xl shadow-xl border border-gray-100 max-h-60 overflow-y-auto">
            {searchResults.map((result, idx) => (
              <div
                key={idx}
                className="px-4 py-3 border-b last:border-0 hover:bg-gray-50 cursor-pointer text-sm text-black"
                onClick={() => selectSearchResult(result)}
              >
                <div className="font-semibold">
                  {result.properties.name || result.properties.street || 'Unknown Place'}
                </div>
                <div className="text-xs text-gray-500 truncate">
                  {[result.properties.street, result.properties.city, result.properties.state].filter(Boolean).join(', ')}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex-1">
        <MapComponent
          onLocationSelect={(lat, lng) => setSelectedLoc({ lat, lng })}
          searchedLocation={searchedLocation}
        />
      </div>

      <div className="absolute bottom-5 left-5 right-5 z-[1000]">
        <button
          onClick={handleConfirm}
          disabled={!selectedLoc}
          className={`w-full py-4 rounded-xl text-white font-bold text-lg shadow-lg transition-colors ${
            selectedLoc ? 'bg-blue-600 hover:bg-blue-700' : 'bg-gray-400 cursor-not-allowed'
          }`}
        >
          {selectedLoc ? '📍 Confirm Location' : 'Please select a location'}
        </button>
      </div>
    </div>
  )
}
