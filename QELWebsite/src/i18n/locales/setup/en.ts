const setup = {
  travelingWave: "Traveling wave",
  modelEquation: "H over ħ equals ω̃c a†a plus ω̃m m†m plus (J − iΓ)(a†m + m†a).",

  principleTitle:
    "Photon and magnon: coupled directly and through a traveling wave.",
  principleBody:
    "A resonant photon mode a and a YIG magnon mode m share a direct coherent coupling J. Both also leak into the same traveling wave; κ and γ are their external losses into it, and β and α their intrinsic losses. The shared traveling wave produces a dissipative coupling Γ = √κγ.",
  rateConvention:
    "Here ω̃c = ωc − i(β + κ) and ω̃m = ωm − i(α + γ) are complex frequencies that include both intrinsic loss and the external loss into the traveling wave. The same wave that adds this external loss also produces the dissipative coupling Γ, so the system stays passive (αβ need not exceed κγ). When J dominates the two levels repel; when Γ dominates they attract.",
  principleReference:
    "Further reading · dissipative magnon–photon coupling (Harder et al., PRL 2018)",
  principleLimit:
    "Conceptual sketch; positions and scale do not represent the real apparatus. The preceding single-YIG apparatus is unchanged.",

  instrumentsTitle: "Back to the instruments",
  instrumentsShort:
    "Choose a label to rotate one instrument and explore its role.",
  instrumentsBody:
    "Return to the complete setup: DC sources, VNA, quantum controller, spectrum analyzer and two RF sources. Choose a label to focus on one instrument. The first six scenes retain their original sequence.",

  heroLead:
    "From the apparatus to the microwave–magnon interaction at its heart.",
  inspect: "Inspect components",
  closeDetails: "Close component details",
  readScene: "Read this scene",
  overviewShort:
    "Measurement, RF sources and quantum control around the apparatus.",
  magnetShort: "Move closer. See field lines across the pole gap.",
  assemblyShort: "Follow the signal: left cable, waveguide, right cable.",
  explodedShort: "Open the assembly. See how its parts relate.",
  yigShort: "One sphere. A collective spin mode.",
  couplingShort:
    "Photon and magnon: coherent coupling J plus dissipative coupling Γ via the traveling wave.",
  title: "Experimental setup",
  photonMode: "Resonant photon mode",
  magnonMode: "Magnon mode",
  coherent: "Coherent coupling",
  dissipative: "Dissipative coupling",
  photonLoss: "Photon intrinsic loss β",
  magnonLoss: "Magnon intrinsic loss α",
  photonRadiation: "Photon external loss κ (into the traveling wave)",
  magnonRadiation: "Magnon external loss γ (into the traveling wave)",
  description:
    "Explore an electromagnet–YIG–waveguide apparatus and laboratory instruments in an interactive 3D journey.",
  kicker: "Interactive experiment",
  subtitle: "Electromagnet · YIG · Waveguide",
  lead: "From the full apparatus to the interaction at its center. Scroll to move closer, or choose a step.",
  prototype:
    "Conceptual model · drawn for clarity: relative proportions differ greatly from the real instruments",
  scroll: "Scroll to explore",
  drag: "Switch to Explore to rotate and zoom",
  stageNavigation: "Explore the setup",
  controls: "Scene controls",
  reset: "Reset view",
  labels: "Labels",
  pause: "Pause field",
  resume: "Play field",
  explore: "Explore",
  followScroll: "Follow scroll",
  exploreHint:
    "Drag to rotate · pinch or wheel to zoom. Choose Follow scroll to return.",
  scrollHint:
    "The camera follows the page. Scroll back to reverse the sequence.",
  previous: "Previous step",
  next: "Next step",
  loading: "Preparing the 3D apparatus…",
  unavailable:
    "3D rendering is unavailable in this browser. You can still explore all seven steps and instrument descriptions in the static previews.",
  lost: "The 3D connection was interrupted. The static model preview remains available.",
  retry: "Retry 3D",
  staticPreview: "Static render of the conceptual apparatus",
  annotationGroup: "Equipment labels",
  partNavigation: "Explore equipment",
  selected: "Selected component",
  field: "Microwave field",
  magnon: "YIG magnon mode",
  energyLabel:
    "Idealized, qualitative exchange between the microwave field and collective spin mode.",
  schematic: "Reference configuration · not a universal apparatus",
  explodedNote: "Exploded teaching view · not the operating arrangement",
  overviewTitle: "The full apparatus",
  overviewBody:
    "The rack faces the magnet. Two DC sources use separate black lead pairs, while raised VNA ports connect through supported blue cables with a gentle descent. The right cable runs behind the apparatus to clear the front view. The small YIG is centered front to back; a yellow cap nearly as tall as the lower pole supports the board.",
  magnetTitle: "The magnetic gap",
  magnetBody:
    "The two small circular pole faces oppose each other. Soft filaments in the detail views show the bias field across the gap and its edge fringing, with light gradients revealing their spatial relationship.",
  assemblyTitle: "At the center",
  assemblyBody:
    "The small YIG sits in the arm’s end window, with its white rod and grooved adapter underneath. The waveguide rests directly on a yellow cap over the lower pole. Light packets travel through the left blue cable, center strip and right blue cable; pause to inspect them.",
  explodedTitle: "An assembly, opened up",
  explodedBody:
    "Smooth pole tips separate to reveal the windowed arm, short white rod, waveguide and yellow cradle. The YIG mounting stays connected in this teaching view.",
  yigTitle: "Meet the YIG sphere",
  yigBody:
    "The white rod holds the dark YIG sphere just above the center conductor. The small clearance and mounting proportions are illustrative, not measured specifications.",
  couplingTitle: "Interactions through a shared waveguide",
  couplingBody:
    "Conceptual sketch: a resonant photon mode a and a magnon mode m share a coherent coupling J. Both leak into the same traveling wave (κ, γ), which adds external loss and a dissipative coupling Γ = √κγ. β and α are their intrinsic losses.",
  holderTitle: "YIG holder",
  holderBody:
    "A screw and washer fix the flat arm to the sample stage. The small YIG sits in its end window; the white rod, grooved adapter and retainers attach underneath the metal plate.",
  frameTitle: "Experimental platform",
  frameBody:
    "The slotted frame carries the electromagnet; an upper lead screw and guide rods position its upper pole. A circular printed cap covers the lower pole and directly supports the waveguide. An independent stage positions the YIG.",
  magnetPartTitle: "Electromagnet housing",
  magnetPartBody:
    "Upper and lower housings enclose opposing smooth circular pole pieces. The upper and lower coils each have their own DC supply: two DC supplies per electromagnet. The blue cables carry microwaves from the VNA.",
  upperPoleTitle: "Upper pole tip",
  upperPoleBody:
    "A circular metallic pole face points down into the experimental gap.",
  lowerPoleTitle: "Lower pole tip",
  lowerPoleBody:
    "The opposing circular pole face points upward, facing the upper tip.",
  waveguideTitle: "Planar waveguide",
  waveguideBody:
    "The center strip and ground regions retain insulating gaps. The board rests on a circular printed cap covering the lower pole. Zoomed views show signal packets entering the left blue cable, crossing the board and leaving through the right blue cable.",
  yigPartTitle: "YIG sphere",
  yigPartBody:
    "One reflective yttrium iron garnet sphere is held by a white rod between the opposing magnetic pole tips, above the waveguide center.",
  conclusionKicker: "Where this leads",
  conclusionTitle: "A platform toward quantum experiments.",
  conclusionBody:
    "Our aim is to use controllable microwave–magnon interactions as a foundation for quantum experiments: preparing, manipulating, and reading out quantum states.",
  conclusionNote:
    "This prototype introduces the apparatus and interaction concept. Quantum operation conditions, protocols, and evidence will be established in the actual experiment.",
  thesisLabel: "Explore the physics",
  thesisTitle:
    "Design of cavity magnonic devices based on the dynamics of cavity magnon polaritons",
  thesisMeta: "Jinwei Rao · PhD thesis · University of Manitoba · 2021",
  thesisAction: "Read the doctoral thesis",
  thesisNote: "Background reading on cavity magnonics.",
  openSetup: "Explore the experimental setup",
  renderAlt:
    "Rendered conceptual electromagnet, planar waveguide, and YIG assembly",
  motionNote:
    "Reduced motion is active. Use the step buttons to inspect each view.",
} as const;
export default setup;
