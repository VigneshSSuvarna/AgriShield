export function scrollToSection(sectionId, reducedMotion = false) {
  if (!sectionId || sectionId === 'top') {
    window.scrollTo({
      top: 0,
      behavior: reducedMotion ? 'auto' : 'smooth',
    })
    return
  }
  const el = document.getElementById(sectionId)
  if (el) {
    el.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth' })
  }
}

export const ANNOUNCEMENT = 'Scan a leaf. Understand the diagnosis.'

export const NAV_LINKS = [
  { label: 'Why It Exists', targetId: 'manifesto' },
  { label: 'Capabilities', targetId: 'features' },
  { label: 'Engines', targetId: 'engines' },
  { label: 'Field to Decision', targetId: 'showcase' },
  { label: 'How It Works', targetId: 'how-it-works' },
  { label: 'Supported Crops', targetId: 'crops' },
]

export const HERO_CONTENT = {
  eyebrow: 'AI CROP-LEAF DISEASE DETECTION',
  headlinePairs: [
    ['Read the leaf.', 'Trust the reason.'],
    ['Spot the blight.', 'Know what changed.'],
  ],
  subcopy:
    'Capture a tomato, potato, or corn leaf photograph and receive an honest diagnosis—complete with Grad-CAM visual attribution, sensor rules, and actionable management steps.',
  primaryCta: 'Get Started',
  secondaryCta: 'See how it works ↓',
  bottomStrip: 'TOMATO · POTATO · CORN — 9 CLASSES',
}

export const MANIFESTO_CONTENT = {
  eyebrow: 'WHY IT EXISTS',
  text: 'Field decisions deserve more than an opaque label. AgriShield pairs leaf-image classification with visual heatmaps, confidence thresholds, and agronomic rules so growers can see where the model looked, understand when a photo is too uncertain to call, and act on clear evidence.',
}

export const FEATURE_TABS = [
  {
    id: 'detection',
    label: 'Leaf Detection',
    eyebrow: '01 / VISION CLASSIFIER',
    title: 'Nine leaf classes across three staple crops.',
    description:
      'Capture or upload a single JPG or PNG leaf photograph up to 10 MB. AgriShield classifies Early Blight, Late Blight, Common Rust, Northern Leaf Blight, and Healthy leaves across Tomato, Potato, and Corn.',
    image: '/images/tomato_late_blight.JPG',
    imageAlt: 'Tomato leaf showing Late Blight lesions',
    visualType: 'photo',
    caption: 'Tomato · Late Blight · Sample specimen',
  },
  {
    id: 'confidence',
    label: 'Honest Confidence',
    eyebrow: '02 / UNCERTAINTY GUARD',
    title: 'Refuses to guess when a leaf is unclear.',
    description:
      'Predictions below the 75% confidence threshold are flagged as "Uncertain" instead of forcing a label. Non-leaf and monochrome uploads are rejected before misleading advice is ever shown.',
    visualType: 'confidence',
    caption: 'Illustrative sample · 75% threshold gate',
  },
  {
    id: 'gradcam',
    label: 'Grad-CAM Vision',
    eyebrow: '03 / VISUAL EXPLAINABILITY',
    title: 'See the exact leaf region driving the call.',
    description:
      'Grad-CAM overlays highlight the necrotic spots, rust pustules, or chlorotic margins that influenced the prediction—paired with counterfactual "what would change this" guidance.',
    image: '/images/potato_early_blight.jpg',
    imageAlt: 'Potato leaf with concentric Early Blight rings',
    visualType: 'gradcam',
    caption: 'Grad-CAM attention bloom · Illustrative sample',
  },
  {
    id: 'sensors',
    label: 'Sensor Intelligence',
    eyebrow: '04 / AGRONOMIC TRUTH TABLE',
    title: 'Combine leaf vision with field sensor readings.',
    description:
      'Optionally enter N, P, K, soil pH, temperature, humidity, soil moisture, and rainfall. AgriShield evaluates agronomic rules R1–R10 (TRUE / FALSE / UNKNOWN) alongside SHAP feature drivers.',
    visualType: 'sensors',
    caption: 'Rules R1–R10 & SHAP drivers · Illustrative sample',
  },
  {
    id: 'reports',
    label: 'Reports & Library',
    eyebrow: '05 / DOCUMENTATION & REFERENCE',
    title: 'Exportable reports, scan history, and field guide.',
    description:
      'Every diagnosis generates a structured Markdown/PDF report with symptoms, causes, and management steps, stored in scan History alongside a searchable 9-class Disease Library.',
    image: '/images/corn_common_rust.JPG',
    imageAlt: 'Corn leaf affected by Common Rust',
    visualType: 'photo',
    caption: 'Corn · Common Rust · Field guide entry',
  },
]

export const CAPABILITY_ROWS = [
  {
    number: '01',
    name: 'Vision',
    summary:
      'Single-leaf JPG/PNG classification (up to 10 MB) across 9 Tomato, Potato, and Corn classes with top-3 probability ranking.',
    tag: 'IMAGE PIPELINE',
  },
  {
    number: '02',
    name: 'Confidence guard',
    summary:
      'Predictions under 75% confidence return "Uncertain", and non-leaf or monochrome images are rejected rather than guessed.',
    tag: 'HONESTY GATE',
  },
  {
    number: '03',
    name: 'Explainability',
    summary:
      'Grad-CAM heatmaps pinpoint influential lesion regions, paired with counterfactual "what would change this" guidance and SHAP drivers.',
    tag: 'XAI LAYER',
  },
  {
    number: '04',
    name: 'Agronomic rules',
    summary:
      'Optional N, P, K, pH, temperature, humidity, moisture, and rainfall inputs evaluated against rules R1–R10 (TRUE / FALSE / UNKNOWN).',
    tag: 'TRUTH TABLE',
  },
  {
    number: '05',
    name: 'Reporting',
    summary:
      'Structured Markdown/PDF diagnosis reports, local scan History, and a searchable Disease Library covering all 9 classes.',
    tag: 'FIELD RECORD',
  },
]

export const SHOWCASE_CONTENT = {
  eyebrow: 'FROM FIELD TO DECISION',
  title: 'Built for outdoor clarity, not black-box guesswork.',
  body: 'A diagnosis sheet lays out the verdict, top-3 class probabilities, symptoms, likely cause, and practical management steps side by side—so you can verify every claim against what you see in the field.',
  image: '/images/tomato_early_blight.JPG',
  imageAlt: 'Tomato leaf with Early Blight concentric lesions',
  card: {
    eyebrow: 'DIAGNOSIS SHEET · ILLUSTRATIVE SAMPLE',
    status: 'Diseased',
    crop: 'Tomato',
    condition: 'Early Blight',
    confidence: '88.4%',
    note: 'Grad-CAM focused on lower-leaf target rings',
  },
}

export const HOW_IT_WORKS_STEPS = [
  {
    number: '01',
    title: 'Capture',
    description:
      'Take a photo or upload a JPG/PNG of a single Tomato, Potato, or Corn leaf (up to 10 MB).',
  },
  {
    number: '02',
    title: 'Analyze',
    description:
      'The model scores all 9 classes, checks the 75% confidence gate, and maps Grad-CAM attention.',
  },
  {
    number: '03',
    title: 'Decide',
    description:
      'Review symptoms, management steps, optional R1–R10 sensor rules, and exportable Markdown/PDF reports.',
  },
]

export const CROPS_MARQUEE = [
  {
    crop: 'Tomato',
    condition: 'Early Blight',
    status: 'Disease',
    image: '/images/tomato_early_blight.JPG',
  },
  {
    crop: 'Tomato',
    condition: 'Late Blight',
    status: 'Disease',
    image: '/images/tomato_late_blight.JPG',
  },
  {
    crop: 'Tomato',
    condition: 'Healthy',
    status: 'Healthy',
    image: '/images/tomato_healthy.JPG',
  },
  {
    crop: 'Potato',
    condition: 'Early Blight',
    status: 'Disease',
    image: '/images/potato_early_blight.jpg',
  },
  {
    crop: 'Potato',
    condition: 'Late Blight',
    status: 'Disease',
    image: '/images/potato_late_blight.JPG',
  },
  {
    crop: 'Potato',
    condition: 'Healthy',
    status: 'Healthy',
    image: '/images/potato_healthy.JPG',
  },
  {
    crop: 'Corn (Maize)',
    condition: 'Common Rust',
    status: 'Disease',
    image: '/images/corn_common_rust.JPG',
  },
  {
    crop: 'Corn (Maize)',
    condition: 'Northern Leaf Blight',
    status: 'Disease',
    image: '/images/corn_northern_leaf_blight.jpg',
  },
  {
    crop: 'Corn (Maize)',
    condition: 'Healthy',
    status: 'Healthy',
    image: '/images/corn_healthy.jpg',
  },
]

export const FOOTER_CONTENT = {
  tagline:
    'Crop-leaf disease detection with visual explainability and honest uncertainty.',
  limitations:
    'Closed-set classifier for 9 leaf classes; low-confidence results are flagged, not guessed.',
  columns: [
    {
      title: 'Product',
      links: [
        { label: 'Get Started', action: 'start' },
        { label: 'How It Works', targetId: 'how-it-works' },
        { label: 'Supported Crops', targetId: 'crops' },
      ],
    },
    {
      title: 'Explainability',
      links: [
        { label: 'Grad-CAM Vision', targetId: 'features' },
        { label: 'Confidence Guard', targetId: 'engines' },
        { label: 'Sensor Rules R1–R10', targetId: 'features' },
      ],
    },
    {
      title: 'Resources',
      links: [
        { label: 'Disease Library', action: 'start' },
        { label: 'Scan History', action: 'start' },
        { label: 'Why It Exists', targetId: 'manifesto' },
      ],
    },
  ],
  copyright: '© 2026 AgriShield',
}
