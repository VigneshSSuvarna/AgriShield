const searchUrl = (platform, keyword) => {
  const query = encodeURIComponent(keyword)

  if (platform === 'Amazon India') {
    return `https://www.amazon.in/s?k=${query}`
  }
  if (platform === 'BigHaat') {
    return `https://www.bighaat.com/search?q=${query}`
  }
  return `https://www.kisanshop.in/search?q=${query}`
}

const platforms = ['Amazon India', 'BigHaat', 'KisanShop']

const createProduct = ({
  name,
  activeIngredient,
  type,
  packSize,
  keywords,
  category,
}) => ({
  name,
  activeIngredient,
  type,
  packSize,
  keywords,
  category,
  links: platforms.map((platform) => ({
    platform,
    url: searchUrl(platform, `${name} ${keywords}`),
  })),
})

const catalog = {
  tomatoHealthy: [
    createProduct({
      name: 'Neem Oil Bio-Fungicide',
      activeIngredient: 'Neem oil',
      type: 'Organic',
      packSize: '500 ml - 1 litre',
      keywords: 'organic preventive spray',
      category: 'Bio-Control',
    }),
    createProduct({
      name: 'Balanced NPK Fertilizer',
      activeIngredient: 'NPK 19:19:19',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 5 kg',
      keywords: 'tomato vegetable crop',
      category: 'Soil Correction',
    }),
  ],
  potatoHealthy: [
    createProduct({
      name: 'Neem Oil Bio-Fungicide',
      activeIngredient: 'Neem oil',
      type: 'Organic',
      packSize: '500 ml - 1 litre',
      keywords: 'organic preventive spray',
      category: 'Bio-Control',
    }),
    createProduct({
      name: 'Balanced Potato NPK',
      activeIngredient: 'NPK with micronutrients',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 5 kg',
      keywords: 'potato fertilizer',
      category: 'Soil Correction',
    }),
  ],
  cornHealthy: [
    createProduct({
      name: 'Neem Oil Bio-Fungicide',
      activeIngredient: 'Neem oil',
      type: 'Organic',
      packSize: '500 ml - 1 litre',
      keywords: 'organic maize preventive spray',
      category: 'Bio-Control',
    }),
    createProduct({
      name: 'Maize Balanced Fertilizer',
      activeIngredient: 'NPK with zinc',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 10 kg',
      keywords: 'corn maize fertilizer',
      category: 'Soil Correction',
    }),
  ],
  tomatoEarlyBlight: [
    createProduct({
      name: 'Mancozeb Fungicide',
      activeIngredient: 'Mancozeb',
      type: 'Chemical',
      packSize: '100 g - 1 kg',
      keywords: 'contact fungicide tomato early blight',
      category: 'Fungicide',
    }),
    createProduct({
      name: 'Copper Oxychloride Fungicide',
      activeIngredient: 'Copper oxychloride',
      type: 'Chemical',
      packSize: '250 g - 1 kg',
      keywords: 'tomato blight',
      category: 'Fungicide',
    }),
  ],
  potatoEarlyBlight: [
    createProduct({
      name: 'Mancozeb Fungicide',
      activeIngredient: 'Mancozeb',
      type: 'Chemical',
      packSize: '100 g - 1 kg',
      keywords: 'potato early blight fungicide',
      category: 'Fungicide',
    }),
  ],
  tomatoLateBlight: [
    createProduct({
      name: 'Copper Oxychloride Fungicide',
      activeIngredient: 'Copper oxychloride',
      type: 'Chemical',
      packSize: '250 g - 1 kg',
      keywords: 'tomato late blight copper fungicide',
      category: 'Fungicide',
    }),
  ],
  potatoLateBlight: [
    createProduct({
      name: 'Copper Oxychloride Fungicide',
      activeIngredient: 'Copper oxychloride',
      type: 'Chemical',
      packSize: '250 g - 1 kg',
      keywords: 'potato late blight copper fungicide',
      category: 'Fungicide',
    }),
  ],
  cornCommonRust: [
    createProduct({
      name: 'Mancozeb Fungicide',
      activeIngredient: 'Mancozeb',
      type: 'Chemical',
      packSize: '100 g - 1 kg',
      keywords: 'maize corn common rust fungicide',
      category: 'Fungicide',
    }),
  ],
  cornNorthernLeafBlight: [
    createProduct({
      name: 'Mancozeb Fungicide',
      activeIngredient: 'Mancozeb',
      type: 'Chemical',
      packSize: '100 g - 1 kg',
      keywords: 'maize northern leaf blight fungicide',
      category: 'Fungicide',
    }),
  ],
  nitrogen: [
    createProduct({
      name: 'Nitrogen Fertilizer',
      activeIngredient: 'Urea or graded nitrogen',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 50 kg',
      keywords: 'nitrogen fertilizer urea agriculture',
      category: 'Soil Correction',
    }),
  ],
  phosphorus: [
    createProduct({
      name: 'Phosphorus Fertilizer',
      activeIngredient: 'DAP / SSP',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 50 kg',
      keywords: 'DAP SSP phosphorus fertilizer',
      category: 'Soil Correction',
    }),
  ],
  potassium: [
    createProduct({
      name: 'Potassium Fertilizer',
      activeIngredient: 'Muriate of potash',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 50 kg',
      keywords: 'MOP potash potassium fertilizer',
      category: 'Soil Correction',
    }),
  ],
  acidicSoil: [
    createProduct({
      name: 'Agricultural Lime',
      activeIngredient: 'Calcium carbonate',
      type: 'Chemical/Soil Amendment',
      packSize: '5 kg - 50 kg',
      keywords: 'agriculture lime soil acidity',
      category: 'Soil Correction',
    }),
  ],
  alkalineSoil: [
    createProduct({
      name: 'Soil Gypsum',
      activeIngredient: 'Calcium sulfate',
      type: 'Chemical/Soil Amendment',
      packSize: '5 kg - 50 kg',
      keywords: 'agriculture gypsum alkaline soil',
      category: 'Soil Correction',
    }),
  ],
  genericSoil: [
    createProduct({
      name: 'Balanced NPK Fertilizer',
      activeIngredient: 'NPK',
      type: 'Chemical/Soil Amendment',
      packSize: '1 kg - 50 kg',
      keywords: 'balanced crop fertilizer',
      category: 'Soil Correction',
    }),
  ],
}

export function getMarketProducts({
  prediction,
  diseaseName,
  crop,
  sensorPrediction,
  logicFlags,
} = {}) {
  const leafText = `${prediction || ''} ${diseaseName || ''}`.toLowerCase()
  const cropText = `${crop || ''}`.toLowerCase()
  const sensorText = `${sensorPrediction || ''}`.toLowerCase()
  const flagsText = Array.isArray(logicFlags)
    ? logicFlags.map((flag) => `${flag.rule || ''} ${flag.status || ''}`).join(' ').toLowerCase()
    : ''

  let key = null

  if (leafText.includes('early') && leafText.includes('blight')) {
    key = cropText.includes('potato') ? 'potatoEarlyBlight' : 'tomatoEarlyBlight'
  } else if (leafText.includes('late') && leafText.includes('blight')) {
    key = cropText.includes('potato') ? 'potatoLateBlight' : 'tomatoLateBlight'
  } else if (leafText.includes('common rust')) {
    key = 'cornCommonRust'
  } else if (leafText.includes('northern') || leafText.includes('leaf blight')) {
    key = 'cornNorthernLeafBlight'
  } else if (leafText.includes('healthy')) {
    key = cropText.includes('potato')
      ? 'potatoHealthy'
      : cropText.includes('corn') || cropText.includes('maize')
        ? 'cornHealthy'
        : 'tomatoHealthy'
  }

  const leafProducts = key ? catalog[key] : catalog.tomatoHealthy

  const soilText = `${sensorText} ${flagsText}`.toLowerCase()
  const soilKeys = new Set()
  const activeFlags = Array.isArray(logicFlags)
    ? logicFlags.filter((flag) => {
        const status = String(flag.status || '').toLowerCase()
        return status.includes('allowed') || status === 'true'
      })
    : []

  activeFlags.forEach((flag) => {
    const rule = String(flag.rule || '').toUpperCase()
    if (rule === 'R1') soilKeys.add('nitrogen')
    if (rule === 'R2') soilKeys.add('phosphorus')
    if (rule === 'R3') soilKeys.add('potassium')
    if (rule === 'R6') soilKeys.add('acidicSoil')
    if (rule === 'R7') soilKeys.add('alkalineSoil')
  })

  if (soilText.includes('nitrogen')) soilKeys.add('nitrogen')
  if (soilText.includes('phosphorus')) soilKeys.add('phosphorus')
  if (soilText.includes('potassium')) soilKeys.add('potassium')
  if (soilText.includes('acidity') || soilText.includes('acidic')) soilKeys.add('acidicSoil')
  if (soilText.includes('alkalin') || soilText.includes('alkali')) soilKeys.add('alkalineSoil')

  const soilProducts = [...soilKeys].flatMap((soilKey) => catalog[soilKey])
  return [...leafProducts, ...soilProducts].filter(
    (product, index, products) =>
      products.findIndex((item) => item.name === product.name) === index
  )
}

export const agronomicDisclaimer =
  'Before purchase or application, verify the product label and local agricultural guidance. Check crop registration, authorized dosage, mixing restrictions, re-entry interval, and pre-harvest interval; use protective equipment and stop applications if local regulations or local experts advise otherwise.'
