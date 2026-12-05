
import { useEffect, useState } from 'react'
import { diseases } from '../data/diseases'

// Local disease photographs
const diseasePhotos = {
  'tomato-healthy': '/images/tomato_healthy.JPG',
  'tomato-early-blight': '/images/tomato_early_blight.JPG',
  'tomato-late-blight': '/images/tomato_late_blight.JPG',

  'potato-healthy': '/images/potato_healthy.JPG',
  'potato-early-blight': '/images/potato_early_blight.jpg',
  'potato-late-blight': '/images/potato_late_blight.JPG',

  'corn-healthy': '/images/corn_healthy.jpg',
  'corn-common-rust': '/images/corn_common_rust.JPG',
  'corn-northern-leaf-blight':
    '/images/corn_northern_leaf_blight.jpg',
}

// Displays photographs in library cards and detail pages

const extendedDiseaseInfo = {
  'tomato-healthy': {
    about: 'A healthy tomato leaf generally has an even green appearance, intact edges and no obvious disease lesions. This classification describes visible leaf condition rather than proving the entire plant is disease-free.',
    spread: 'Healthy leaves do not have an identified infection. However, tomato plants can develop problems due to moisture, nutrient imbalance, pests or exposure to pathogens.',
    prevention: 'Inspect the plant regularly, including lower leaves and stems. Water near the roots, maintain good air circulation and remove fallen or decaying plant material.',
  },
  'tomato-early-blight': {
    about: 'Early blight is a common fungal disease of tomato plants associated with Alternaria species. It often begins on older, lower leaves and produces brown lesions with concentric rings resembling a target. Severe infection can cause yellowing, leaf loss and reduced plant productivity.',
    spread: 'The pathogen can survive in infected crop debris. Spores spread through rain splash, irrigation water and other movement around plants. Warm conditions combined with leaf moisture can encourage new infections.',
    prevention: 'Rotate crops, remove infected plant debris, avoid overhead irrigation and improve air circulation. Monitor lower leaves for the first signs of infection and seek local agricultural advice about appropriate disease management.',
  },
  'tomato-late-blight': {
    about: 'Late blight is a potentially destructive disease caused by Phytophthora infestans, a water-mould organism. It can affect tomato leaves, stems and fruits. Dark, water-soaked lesions may expand rapidly, sometimes leading to extensive plant damage.',
    spread: 'Cool, humid and wet conditions favour infection. Spores can spread through air and water from infected plants, allowing outbreaks to develop quickly when the weather is favourable.',
    prevention: 'Inspect plants frequently during wet weather, use healthy planting material, avoid prolonged leaf wetness and remove infected plants according to local guidance. Suspected late blight should be assessed promptly because nearby crops may also be at risk.',
  },
  'potato-healthy': {
    about: 'A healthy potato leaf usually shows normal green colour and leaf structure without distinct blight lesions. Healthy foliage supports photosynthesis and contributes to tuber development.',
    spread: 'A leaf without visible disease can still experience environmental stress. Symptoms may develop later because of pests, nutrient problems, unsuitable watering or infectious diseases.',
    prevention: 'Use healthy seed potatoes, monitor foliage regularly, manage watering carefully and remove volunteer potato plants when appropriate. Examine the whole crop rather than relying on one leaf.',
  },
  'potato-early-blight': {
    about: 'Potato early blight is a fungal disease commonly caused by Alternaria solani. Symptoms often appear on older leaves as dark spots with concentric rings and surrounding yellow tissue. Extensive damage can reduce the healthy leaf area needed for tuber growth.',
    spread: 'The fungus survives in infected plant debris and can spread through spores carried by wind and splashing water. Disease development is influenced by weather, leaf wetness and plant stress.',
    prevention: 'Use healthy planting material, maintain balanced nutrition, rotate crops and manage infected debris. Inspect older leaves regularly and follow locally recommended integrated disease-management practices.',
  },
  'potato-late-blight': {
    about: 'Potato late blight is caused by Phytophthora infestans. It can damage foliage, stems and potato tubers. Lesions may appear water-soaked and turn dark brown or black, while infected tubers can develop internal discolouration and rot.',
    spread: 'The organism spreads rapidly under cool, wet conditions. Infected potato plants, tubers and volunteer plants can provide sources of infection, while spores can move through the air and water.',
    prevention: 'Use disease-free seed tubers, control volunteer potato plants, monitor crops during wet weather and promptly investigate suspicious symptoms. Follow region-specific late-blight control recommendations.',
  },
  'corn-healthy': {
    about: 'A healthy corn leaf generally has continuous green tissue without characteristic rust pustules or elongated leaf-blight lesions. Healthy foliage is important for photosynthesis and grain development.',
    spread: 'Healthy status means no target disease signs were identified in the evaluated image. It does not rule out hidden infections, pest damage or nutrient-related stress elsewhere on the plant.',
    prevention: 'Monitor leaves at different heights, maintain balanced crop nutrition, select suitable hybrids and inspect the crop after extended periods of wet or humid weather.',
  },
  'corn-common-rust': {
    about: 'Common rust of corn is caused by the fungus Puccinia sorghi. The disease produces raised, cinnamon-brown pustules on leaf surfaces. Heavy infection can damage leaf tissue and reduce photosynthetic activity.',
    spread: 'Rust spores travel through the wind. Disease development is favoured by moderate temperatures, high humidity and periods of leaf wetness.',
    prevention: 'Select resistant corn hybrids where available and monitor crops for increasing pustule development. Management decisions depend on crop growth stage, disease severity and local agricultural guidance.',
  },
  'corn-northern-leaf-blight': {
    about: 'Northern corn leaf blight is caused by the fungus Exserohilum turcicum. It is recognised by long, grey-green to tan lesions that may become cigar-shaped. Severe infections reduce the amount of healthy photosynthetic leaf tissue.',
    spread: 'The pathogen can survive in infected corn residue. Spores spread to new leaves, especially when moisture and humidity favour infection.',
    prevention: 'Use resistant hybrids where suitable, manage infected crop residue and consider crop rotation. Scout plants regularly, especially when prolonged humid or wet conditions are expected.',
  },
}

function DiseasePhoto({ disease, variant = 'card' }) {
  const [imageFailed, setImageFailed] = useState(false)

  const imagePath = diseasePhotos[disease.id]
  const isDetail = variant === 'detail'

  // Consistent image dimensions for all detail pages
  const detailFrame =
    'flex h-[260px] w-full items-center justify-center ' +
    'bg-paper-alt p-3 sm:h-[320px] sm:p-5 lg:h-[380px]'

  const cardFrame =
    'h-44 w-full overflow-hidden bg-paper-alt sm:h-48'

  if (!imagePath || imageFailed) {
    return (
      <div className={isDetail ? detailFrame : cardFrame}>
        <div className="flex h-full w-full items-center justify-center">
          <p className="text-sm text-ink-muted">
            Photograph unavailable
          </p>
        </div>
      </div>
    )
  }

  // Full image on disease details page
  if (isDetail) {
    return (
      <div className={detailFrame}>
        <img
          src={imagePath}
          alt={`Full photograph of ${disease.crop} - ${disease.name}`}
          className="block h-auto w-auto max-h-full max-w-full object-contain"
          onError={() => setImageFailed(true)}
        />
      </div>
    )
  }

  // Cropped thumbnail on library cards
  return (
    <div className={cardFrame}>
      <img
        src={imagePath}
        alt={`${disease.crop} - ${disease.name}`}
        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.025]"
        loading="lazy"
        onError={() => setImageFailed(true)}
      />
    </div>
  )
}

function DiseaseInfo() {
  const [selectedCrop, setSelectedCrop] = useState('All')
  const [search, setSearch] = useState('')
  const [selectedDisease, setSelectedDisease] = useState(null)

  // Scroll to top when switching between screens
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [selectedDisease])

  // Search and filter diseases
  const filteredDiseases = diseases.filter((disease) => {
    const matchesCrop =
      selectedCrop === 'All' ||
      disease.crop === selectedCrop

    const matchesSearch =
      `${disease.crop} ${disease.name} ${disease.description}`
        .toLowerCase()
        .includes(search.trim().toLowerCase())

    return matchesCrop && matchesSearch
  })

  function openDisease(disease) {
    setSelectedDisease(disease)
  }

  function backToLibrary() {
    setSelectedDisease(null)
  }

  // ==========================================
  // INDIVIDUAL DISEASE DETAILS PAGE
  // ==========================================

  if (selectedDisease) {
    return (
      <main className="animate-page-enter mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-12">

        {/* Back to library */}
        <button
          type="button"
          onClick={backToLibrary}
          className="inline-flex items-center gap-2 rounded border border-rule-strong bg-card px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:bg-paper-alt"
        >
          <span aria-hidden="true">&larr;</span>
          Back to Disease Library
        </button>

        <p className="mt-8 font-mono text-xs font-medium uppercase tracking-widest text-accent">
          AGRISHIELD / DISEASE DETAILS
        </p>

        <section className="mt-4 overflow-hidden rounded-lg border border-rule bg-card">

          {/* Disease heading */}
          <div className="border-b border-rule bg-paper-alt/80 p-6 sm:p-8">

            <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">

              <div>
                <p className="font-mono text-xs font-medium uppercase tracking-wider text-accent">
                  {selectedDisease.crop}
                </p>

                <h1 className="mt-2 font-serif text-3xl font-semibold leading-tight text-ink sm:text-4xl">
                  {selectedDisease.name}
                </h1>
              </div>

              <span
                className={`self-start rounded border px-3 py-1 font-mono text-xs font-semibold uppercase tracking-wider sm:self-center ${
                  selectedDisease.healthy
                    ? 'border-healthy/30 bg-healthy-soft text-healthy'
                    : 'border-disease/30 bg-disease-soft text-disease'
                }`}
              >
                {selectedDisease.healthy
                  ? 'Healthy'
                  : 'Disease'}
              </span>

            </div>

          </div>

          {/* Full photograph without any extra image link */}
          <DiseasePhoto
            key={selectedDisease.id}
            disease={selectedDisease}
            variant="detail"
          />



          {/* Combined overview and explanation */}
          <div className="border-t border-rule bg-card p-5 sm:p-6">
            <p className="font-mono text-xs font-medium uppercase tracking-wider text-accent">
              CROP INFORMATION
            </p>

            <h2 className="mt-2 font-serif text-2xl font-semibold text-ink">
              Overview
            </h2>

            <p className="mt-3 text-base leading-7 text-ink-muted">
              {selectedDisease.description}
            </p>

            <p className="mt-3 text-sm leading-7 text-ink-muted sm:text-base">
              {extendedDiseaseInfo[selectedDisease.id]?.about}
            </p>
          </div>
        </section>

        {/* Symptoms and cause */}
        <div className="mt-5 grid items-stretch gap-4 md:grid-cols-2">

          <section className="rounded-lg border border-rule bg-card p-5 sm:p-6">
            <p className="font-mono text-xs font-medium uppercase tracking-wider text-accent">
              01 / IDENTIFICATION
            </p>

            <h2 className="mt-2 font-serif text-xl font-semibold text-ink">
              {selectedDisease.healthy
                ? 'Healthy Leaf Characteristics'
                : 'Common Symptoms'}
            </h2>

            <div className="my-4 border-t border-rule" />

            {selectedDisease.symptoms?.length > 0 ? (
              <ul className="list-disc space-y-2 pl-5 text-sm leading-6 text-ink-muted marker:text-accent sm:text-base">
                {selectedDisease.symptoms.map((symptom, index) => (
                  <li key={index}>{symptom}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-ink-muted">
                No symptom information available.
              </p>
            )}
          </section>

          <section className="rounded-lg border border-rule bg-card p-5 sm:p-6">
            <p className="font-mono text-xs font-medium uppercase tracking-wider text-accent">
              02 / EXPLANATION
            </p>

            <h2 className="mt-2 font-serif text-xl font-semibold text-ink">
              {selectedDisease.healthy
                ? 'Plant Health Status'
                : 'Cause and Spread'}
            </h2>

            <div className="my-4 border-t border-rule" />

            <p className="text-sm leading-6 text-ink-muted sm:text-base">
              {selectedDisease.healthy
                ? 'No characteristic disease symptoms are visible in this reference example. A healthy-looking leaf does not necessarily mean the entire plant is free from disease or environmental stress.'
                : selectedDisease.cause ||
                  'The specific cause is not available.'}
            </p>

            <p className="mt-3 text-sm leading-6 text-ink-muted sm:text-base">
              {extendedDiseaseInfo[selectedDisease.id]?.spread}
            </p>
          </section>
        </div>

        {/* Management and prevention */}
        <div className="mt-4 grid items-stretch gap-4 md:grid-cols-2">

          <section className="rounded-lg border border-rule bg-card p-5 sm:p-6">
            <p className="font-mono text-xs font-medium uppercase tracking-wider text-accent">
              03 / MANAGEMENT
            </p>

            <h2 className="mt-2 font-serif text-xl font-semibold text-ink">
              {selectedDisease.healthy
                ? 'Plant Care Guidance'
                : 'Management Guidance'}
            </h2>

            <div className="my-4 border-t border-rule" />

            {selectedDisease.management?.length > 0 ? (
              <ul className="list-disc space-y-2 pl-5 text-sm leading-6 text-ink-muted marker:text-accent sm:text-base">
                {selectedDisease.management.map((tip, index) => (
                  <li key={index}>{tip}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-ink-muted">
                No management information available.
              </p>
            )}
          </section>

          <section className="rounded-lg border border-rule bg-card p-5 sm:p-6">
            <p className="font-mono text-xs font-medium uppercase tracking-wider text-accent">
              04 / PREVENTION
            </p>

            <h2 className="mt-2 font-serif text-xl font-semibold text-ink">
              Prevention and Monitoring
            </h2>

            <div className="my-4 border-t border-rule" />

            <p className="text-sm leading-6 text-ink-muted sm:text-base">
              {extendedDiseaseInfo[selectedDisease.id]?.prevention ||
                'Prevention information is not available.'}
            </p>
          </section>
        </div>

        {/* Bottom back button */}
        <div className="mt-8 flex justify-start border-t border-rule pt-6">

          <button
            type="button"
            onClick={backToLibrary}
            className="rounded-md bg-accent px-6 py-3.5 text-sm font-semibold text-card transition-colors hover:bg-accent-hover sm:text-base"
          >
            Back to Disease Library
          </button>

        </div>

      </main>
    )
  }

  // ==========================================
  // MAIN DISEASE LIBRARY PAGE
  // ==========================================

  return (
    <main className="animate-page-enter mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">

      {/* Page heading */}
      <div className="border-b border-rule pb-6">

        <p className="font-mono text-xs font-medium uppercase tracking-widest text-accent">
          AGRISHIELD / CROP KNOWLEDGE BASE
        </p>

        <h1 className="mt-3 font-serif text-3xl font-semibold text-ink sm:text-4xl">
          Disease Information Library
        </h1>

        <p className="mt-2.5 max-w-2xl text-base text-ink-muted">
          Explore the crop conditions supported by AgriShield,
          including common symptoms and basic management guidance.
        </p>

      </div>

      {/* Search and crop filters */}
      <div className="mt-8 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">

        <div className="w-full lg:max-w-md">

          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search crop or disease..."
            aria-label="Search crop diseases"
            className="w-full rounded-md border border-rule-strong bg-card px-4 py-3 text-sm text-ink placeholder:text-ink-faint transition-colors focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
          />

        </div>

        <div className="flex flex-wrap gap-2">

          {['All', 'Tomato', 'Potato', 'Corn'].map((crop) => (

            <button
              key={crop}
              type="button"
              onClick={() => setSelectedCrop(crop)}
              aria-pressed={selectedCrop === crop}
              className={`rounded border px-4 py-2 text-sm font-medium transition-colors ${
                selectedCrop === crop
                  ? 'border-ink bg-ink text-paper'
                  : 'border-rule-strong bg-card text-ink-muted hover:border-ink hover:text-ink'
              }`}
            >
              {crop === 'All' ? 'All Crops' : crop}
            </button>

          ))}

        </div>

      </div>

      {/* Class count */}
      <p className="mt-6 border-b border-rule pb-3 font-mono text-xs uppercase tracking-wider text-ink-faint">
        Showing {filteredDiseases.length} of {diseases.length} classes
      </p>

      {/* Disease cards */}
      <div className="mt-5 grid gap-4 md:grid-cols-2">

        {filteredDiseases.map((disease) => (

          <button
            key={disease.id}
            type="button"
            onClick={() => openDisease(disease)}
            className="group flex flex-col overflow-hidden rounded-lg border border-rule bg-card text-left transition-colors hover:border-accent"
          >

            {/* Cropped card photograph */}
            <div className="overflow-hidden border-b border-rule bg-paper-alt">

              <DiseasePhoto
                key={disease.id}
                disease={disease}
                variant="card"
              />

            </div>

            {/* Card information */}
            <div className="flex flex-1 flex-col justify-between p-5 sm:p-6">

              <div>

                <div className="flex flex-wrap items-start justify-between gap-3">

                  <div>
                    <p className="font-mono text-xs uppercase tracking-wider text-ink-muted">
                      {disease.crop}
                    </p>

                    <h2 className="mt-1 font-serif text-xl font-semibold text-ink">
                      {disease.name}
                    </h2>
                  </div>

                  {/* Health status */}
                  <span
                    className={`shrink-0 rounded border px-2.5 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wider ${
                      disease.healthy
                        ? 'border-healthy/30 bg-healthy-soft text-healthy'
                        : 'border-disease/30 bg-disease-soft text-disease'
                    }`}
                  >
                    {disease.healthy
                      ? 'Healthy'
                      : 'Disease'}
                  </span>

                </div>

                <p className="mt-4 line-clamp-2 text-sm leading-relaxed text-ink-muted">
                  {disease.description}
                </p>

              </div>

              {/* View Details */}
              <p className="mt-5 flex items-center font-mono text-xs font-medium uppercase tracking-wider text-accent group-hover:text-accent-hover">

                View Details

                <span
                  className="ml-2 transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                >
                  &rarr;
                </span>

              </p>

            </div>

          </button>

        ))}

      </div>

      {/* No search results */}
      {filteredDiseases.length === 0 && (
        <div className="mt-8 rounded-lg border border-rule bg-card p-8 text-center text-sm text-ink-muted">
          No matching crop conditions found.
        </div>
      )}

    </main>
  )
}

export default DiseaseInfo
