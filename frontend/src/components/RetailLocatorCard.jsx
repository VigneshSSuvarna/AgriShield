import { useEffect, useState } from 'react'

function RetailLocatorCard({ crop = 'Crop', predictedLabel = '' }) {
  const [location, setLocation] = useState('')
  const [coordinates, setCoordinates] = useState(null)
  const [locationStatus, setLocationStatus] = useState(() =>
    navigator.geolocation
      ? 'Getting your location...'
      : 'Enter a city, town, or 6-digit PIN code.'
  )
  const [mapUrl, setMapUrl] = useState('')

  useEffect(() => {
    if (!navigator.geolocation) {
      return
    }

    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setCoordinates({ lat: coords.latitude, lng: coords.longitude })
        setLocationStatus('Using your current location')
      },
      () => {
        setCoordinates(null)
        setLocationStatus('Location access denied. Enter a city, town, or PIN code.')
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 }
    )
  }, [])

  function openNearbyStores() {
    let url
    const trimmed = location.trim()

    if (trimmed) {
      url = `https://www.google.com/maps/search/agri+input+fertilizer+shop+seed+store+KVK+near+${encodeURIComponent(trimmed)}`
    } else if (coordinates) {
      url = `https://www.google.com/maps/search/agri+input+fertilizer+shop+seed+store+KVK/@${coordinates.lat},${coordinates.lng},14z`
    } else {
      setLocationStatus('Enter a city, town, or 6-digit PIN code first.')
      return
    }

    setMapUrl(url)
    window.open(url, '_blank', 'noopener,noreferrer')
  }

  function handleSubmit(event) {
    event.preventDefault()
    openNearbyStores()
  }

  return (
    <article className="mt-6 rounded-lg border border-rule bg-card p-5 sm:p-7">
      <div className="border-b border-rule pb-3">
        <p className="font-mono text-[11px] uppercase tracking-wider text-accent">
          Local Agri Inputs
        </p>
        <h2 className="mt-1 font-serif text-xl font-semibold text-ink">
          Find Nearby Agri-Retail Stores
        </h2>
        <p className="mt-1.5 text-sm text-ink-muted">
          Fertilizer dealers, seed stores, KVKs and Raitha Samparka Kendras for {crop}
          {predictedLabel ? ` - ${predictedLabel}` : ''}.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-3 sm:flex-row">
        <label className="flex-1">
          <span className="sr-only">City, town or PIN code</span>
          <input
            type="text"
            value={location}
            onChange={(event) => setLocation(event.target.value)}
            placeholder="City, town or 6-digit PIN code"
            className="w-full rounded border border-rule-strong bg-paper px-3.5 py-3 text-sm text-ink placeholder:text-ink-faint focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
          />
        </label>
        <button
          type="submit"
          className="rounded-md bg-accent px-5 py-3 text-sm font-semibold text-card transition-colors hover:bg-accent-hover"
        >
          Open nearby shops
        </button>
      </form>

      <p className="mt-3 text-xs text-ink-faint" role="status">
        {locationStatus}
      </p>

      {mapUrl && (
        <a
          href={mapUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-3 inline-block text-xs font-semibold text-accent underline"
        >
          Open the latest map results
        </a>
      )}
    </article>
  )
}

export default RetailLocatorCard
