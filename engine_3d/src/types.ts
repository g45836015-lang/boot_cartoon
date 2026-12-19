export interface WordTiming {
  word: string;
  start: number;
  end: number;
}

export type ExpressionName =
  | 'neutral'
  | 'happy'
  | 'excited'
  | 'smile_closed'
  | 'smug'
  | 'thinking'
  | 'curious'
  | 'suspicious'
  | 'confused'
  | 'shocked'
  | 'mindblown'
  | 'worried'
  | 'sad'
  | 'crying'
  | 'angry'
  | 'furious'
  | 'tired'
  | 'money_eyes'
  | 'star_eyes'
  | 'determined'
  | 'wink'
  | 'oops';

export type FaceExtra =
  | 'none'
  | 'sweat_drop'
  | 'tear_drop'
  | 'anger_vein'
  | 'blush'
  | 'sparkle';

export type GestureName =
  | 'idle'
  | 'talk'
  | 'point_up'
  | 'point_command'
  | 'present_object'
  | 'give_item'
  | 'receive_item'
  | 'push_wheel'
  | 'hammer_tap'
  | 'smash_attack'
  | 'duck_cover'
  | 'celebrate'
  | 'shocked_hands'
  | 'facepalm'
  | 'carry_box'
  | 'walk'
  | 'cry_hands'
  | 'nod'
  | 'inspect_lean'
  | 'forge_strike'
  | 'push_gate'
  | 'knockdown_victim'
  | 'aim_arrow';

export type AccessoryName =
  | 'beret'
  | 'scarf'
  | 'suit_tie'
  | 'glasses'
  | 'crown'
  | 'chef_hat'
  | 'hard_hat'
  | 'cap';

export type EnvironmentType =
  | 'bank_counter'
  | 'vault_room'
  | 'street_plaza'
  | 'factory_floor'
  | 'office_desk'
  | 'stage_spotlight'
  | 'city_rooftop'
  | 'bakery_shop'
  | 'ocean_harbor'
  | 'palace_throne'
  | 'battlefield'
  | 'space_launch'
  | 'mansion_exterior'
  | 'market_square'
  | 'underground_mine'
  | 'government_hall';

export type CameraMoveType =
  | 'dolly_in'
  | 'dolly_out'
  | 'orbit_left'
  | 'orbit_right'
  | 'pan_left'
  | 'pan_right'
  | 'low_angle_push'
  | 'over_shoulder'
  | 'vault_reveal'
  | 'wide_establishing'
  | 'crane_up';

export type OutfitStyle = 'casual' | 'suit' | 'overalls' | 'guard' | 'prisoner' | 'king';

export interface CharacterSpec {
  id: string;
  role: string;
  shirtColor: string;
  pantsColor?: string;
  skinColor?: string;
  outfitStyle?: OutfitStyle;
  accessories?: AccessoryName[];
  scale?: number;
}

export interface CharacterPoseInShot {
  characterId: string;
  position: [number, number, number];
  rotationY?: number;
  gesture: GestureName;
  gestureTriggerSec?: number; // disparado ~0.18s antes da palavra-alvo
  expression: ExpressionName;
  expressionAlt?: ExpressionName;
  expressionAltSec?: number;
  extra?: FaceExtra;
  heldProp?: ScenePropSpec['type'];
  // v10.15: objeto ÚNICO paramétrico (forma × acabamento × etiqueta gravada)
  shape?: string;
  finish?: string;
  label?: string;
  scale?: number;
  heldHand?: 'right' | 'left' | 'both';
  walkEndPosition?: [number, number, number];
}

export type CrowdFormation = 'crowd' | 'line' | 'circle' | 'on_prop';

// v10.17: multidão/grupo leve — desenhado com InstancedMesh (2 draw calls para N bonecos)
// v10.19: `theme` dá IDENTIDADE à multidão (paleta temática + rostos, fim dos "pinos neon")
export interface CrowdSpec {
  count: number;
  formation: CrowdFormation;
  position?: [number, number, number];
  anchorPropId?: string;
  triggerSec?: number;
  theme?: 'civilians' | 'military' | 'students' | 'workers' | 'animals';
}

// v10.19: MUNDO 100% DINÂMICO — substitui os 16 cenários fixos de Environments3D.
// O LLM/pipeline descreve atmosfera + chão + cenografia do perímetro por shot.
export interface WorldAtmosphere {
  skyColor: string;
  fogColor: string;
  fogDensity: number;
  ambientColor: string;
  directionalColor: string;
  isIndoor: boolean;
}

export type WorldGroundPattern =
  | 'rail_tracks'
  | 'crop_rows'
  | 'water_waves'
  | 'sand_dunes'
  | 'asphalt_road'
  | 'wood_planks'
  | 'stone_floor'
  | 'plain';

export interface WorldGround {
  surfaceType: string;
  primaryColor: string;
  secondaryColor: string;
  pattern: WorldGroundPattern;
}

export type ScatterShapeType =
  | 'wheat_stalk'
  | 'pine_tree'
  | 'deciduous_tree'
  | 'rock_formation'
  | 'mountain_peak'
  | 'wooden_fence'
  | 'building_block'
  | 'ocean_wave'
  | 'street_lamp'
  | 'cloud_puff';

export interface ScatterItem {
  shapeType: ScatterShapeType;
  color: string;
  secondaryColor: string;
  count: number;
  minScale: number;
  maxScale: number;
  distribution: 'horizon_ring' | 'both_sides' | 'grid_rows';
}

export interface WorldSpec {
  atmosphere: WorldAtmosphere;
  ground: WorldGround;
  perimeterScatter: ScatterItem[];
}

export interface ScenePropSpec {
  type:
    | 'cheese_wheel'
    | 'mallet'
    | 'bow'
    | 'vault_door'
    | 'vault_shelves'
    | 'coin_stack'
    | 'cash_bundle'
    | 'wooden_crate'
    | 'gold_bar'
    | 'briefcase'
    | 'bread_loaf'
    | 'pastry_cake'
    | 'trophy'
    | 'cat_3d'
    | 'dog_3d'
    | 'custom_3d'
    | 'hourglass'
    | 'contract_paper'
    | 'newspaper'
    | 'stamp_seal'
    | 'globe'
    | 'crown_pedestal'
    | 'soda_can'
    | 'submarine'
    | 'ship'
    | 'warship_fleet'
    | 'cannon_3d'
    | 'explosion_smoke'
    | 'sword_shield'
    | 'treasure_chest'
    | 'document_scroll'
  | 'car_3d'
  | 'rocket'
  | 'computer_3d'
  | 'red_button'
  | 'bottle_3d'
  | 'flag_3d'
  | 'flower_3d'
  | 'bulb_3d'
  | 'mansion_3d'
  | 'chart_up'
  | 'chart_down'
  | 'crate_stack'
  | 'cheese_pile'
  | 'butter_block'
  | 'earth_layers'
  | 'mine_cart';
  position: [number, number, number];
  endPosition?: [number, number, number];
  rotationY?: number;
  scale?: number;
  animate?: 'none' | 'spin' | 'roll_x' | 'hammer_hit' | 'door_open' | 'bounce_in' | 'float' | 'hand_off' | 'bob_waves' | 'recoil' | 'launch_fly' | 'rupture' | 'flow';
  triggerSec?: number;
  /** Tempo (segundos dentro do shot) da ruptura — usado por giant_barrel em animate='rupture'. */
  ruptureSec?: number;
  /** Tempo (segundos dentro do shot) do impacto do raio — usado por medieval_tower. */
  impactSec?: number;
  /** Tempo (segundos dentro do shot) do início das fagulhas — usado por campfire. */
  sparkSec?: number;
  /** Tempo (segundos dentro do shot) em que as brasas acendem sob os pedaços — usado por campfire. */
  emberSec?: number;
  /** Tempo (segundos dentro do shot) em que as chamas começam a crescer — usado por campfire. */
  flameStartSec?: number;
  /** Tempo (segundos dentro do shot) em que as chamas alcançam a intensidade plena — usado por campfire. */
  flameFullSec?: number;
  color?: string;
  label?: string;
  // v10.19: objeto de domínio composto por PRIMITIVAS (canhão, trem, emu, avião...)
  shape?: string;
  finish?: string;
  parts?: Custom3DPart[];
  // v10.24: campos de EVENTO BATTERY — valores LOCAIS ao shot (segundos)
  forgeStrikeTimes?: number[];   // anvil_forge: momentos das pancadas (locais ao shot)
  forgeTotalStrikes?: number;     // anvil_forge: total de pancadas para deformação progressiva
  gateResistEndSec?: number;       // heavy_gate: fim da fase de resistência (locais ao shot)
  gateSlowEndSec?: number;         // heavy_gate: fim da fase lenta / início da aceleração
  gateOpenEndSec?: number;         // heavy_gate: fim da aceleração (porta chega no ângulo final)
  gateRestAngle?: number;          // heavy_gate: ângulo de repouso (aberto) — radianos
  arrowStartSec?: number;          // training_arrow: lançamento (local ao shot)
  arrowFlightSec?: number;         // training_arrow: duração do voo — segundos
  arrowDelta?: [number, number, number]; // training_arrow: deslocamento do alvo (world offsets)
  targetHitSec?: number;           // training_target: impacto (local ao shot)
  targetImpactDx?: number;         // training_target: deslocamento do golpe (world offsets, x)
  approachEndSec?: number;         // creature_beast: fim da aproximação (local ao shot)
  approachStartOffset?: number;    // creature_beast: distância inicial de partida (world offsets, x)
  prepSec?: number;                // creature_beast: preparação (local ao shot)
  lungeSec?: number;               // creature_beast: investida (local ao shot)
  lungeExt?: number;               // creature_beast: extensão da investida (world offsets, x)
}

// v10.19: uma primitiva de um `custom_3d` — qualquer objeto real vira composição leve
export interface Custom3DPart {
  shape: 'box' | 'cylinder' | 'sphere' | 'cone' | 'torus';
  size: [number, number, number];
  pos: [number, number, number];
  rot?: [number, number, number];
  color: string;
  metal?: boolean;
}

export interface InfoPropSpec {
  style: 'sign_board' | 'calendar_3d' | 'counter_3d' | 'stamp_banner';
  title: string;
  subtitle?: string;
  position: [number, number, number];
  rotationY?: number;
  triggerSec: number; // aparece exatamente na palavra correspondente (Regra 3)
  accentColor?: string;
}

export interface ShotSpec {
  id: number;
  startSec: number;
  endSec: number;
  narrationText: string;
  // v10.17 item 3: multidões leves via InstancedMesh (1 draw call por mesh)
  crowds?: CrowdSpec[];
  environment: EnvironmentType;
  // v10.19: mundo DINÂMICO por shot (céu/chão/perímetro) — substitui o cenário fixo
  worldSpec?: WorldSpec;
  lightingMood?: 'warm_studio' | 'dramatic_vault' | 'sunny_plaza' | 'cool_night';
  cameraMove: CameraMoveType;
  cameraTarget: [number, number, number];
  cameraStartPos?: [number, number, number];
  cameraEndPos?: [number, number, number];
  characters: CharacterPoseInShot[];
  props: ScenePropSpec[];
  infoProps?: InfoPropSpec[];
  sfxEvents?: Array<{
    type: 'thud' | 'hammer_tap' | 'pop' | 'vault_open' | 'whoosh' | 'cash_ding';
    timeSec: number;
  }>;
}

export interface ScenePlan {
  title: string;
  language: 'pt' | 'en';
  fps: number;
  width: number;
  height: number;
  durationSec: number;
  audioFile: string; // relativo a public/ ou URL servido pelo Remotion
  bgmFile?: string;
  wordTimings: WordTiming[];
  charactersCatalog: CharacterSpec[];
  shots: ShotSpec[];
}
