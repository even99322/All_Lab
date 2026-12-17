const setup = {
  travelingWave: "行波",
  modelEquation: "H 除以 ħ 等於 ω̃c a†a 加 ω̃m m†m 加 (J − iΓ)(a†m + m†a)。",

  principleTitle: "光子與磁振子：直接耦合，也透過行波耦合。",
  principleBody:
    "共振光子模態 a 與 YIG 磁振子模態 m 之間有直接的相干耦合 J；兩者也都把能量漏到同一條行波，κ、γ 是各自漏到行波的外部損耗，β、α 是各自的內部損耗。共用行波產生耗散耦合 Γ = √κγ。",
  rateConvention:
    "其中 ω̃c = ωc − i(β + κ)、ω̃m = ωm − i(α + γ) 是複數頻率，同時包含內部損耗與漏到行波的外部損耗；同一條行波既讓各模態多了外部損耗，也產生耗散耦合 Γ，因此系統保持被動（αβ 不須大於 κγ）。J 主導時兩模態能級互斥，Γ 主導時能級相吸。",
  principleReference:
    "延伸閱讀 · 耗散磁振子–光子耦合（Harder et al., PRL 2018）",
  principleLimit:
    "概念示意；位置與比例不代表實際架設。前面的單顆 YIG 實體架設維持原樣。",

  instrumentsTitle: "回到儀器全景",
  instrumentsShort: "點選儀器標籤，單獨旋轉觀察並了解用途。",
  instrumentsBody:
    "回到完整架設，查看 DC 電源、VNA、量子控制器、頻譜分析儀與兩種 RF 訊號源。點選標籤即可聚焦到該儀器；前六幕的探索流程維持原有順序。",

  heroLead: "從宏觀裝置，走近微波與磁振子的交互作用。",
  inspect: "元件解讀",
  closeDetails: "關閉元件解讀",
  readScene: "解讀這一幕",
  overviewShort: "微波量測、訊號產生與量子控制，圍繞中央實驗裝置。",
  magnetShort: "走近磁極，看見間隙中的磁力線。",
  assemblyShort: "訊號沿左側微波線，穿過波導，再由右側傳出。",
  explodedShort: "展開磁極，看清元件的相對位置。",
  yigShort: "一顆小球，承載集體自旋模態。",
  couplingShort: "光子與磁振子：相干耦合 J，加上行波帶來的耗散耦合 Γ。",
  title: "實驗架設",
  photonMode: "共振光子模態",
  magnonMode: "磁振子模態",
  coherent: "相干耦合",
  dissipative: "耗散耦合",
  photonLoss: "光子內部損耗 β",
  magnonLoss: "磁振子內部損耗 α",
  photonRadiation: "光子外部損耗 κ（漏到行波）",
  magnonRadiation: "磁振子外部損耗 γ（漏到行波）",
  description: "以互動 3D 視角探索電磁鐵、YIG、微波波導與實驗室儀器。",
  kicker: "互動實驗探索",
  subtitle: "電磁鐵 · YIG · 微波波導",
  lead: "從完整架設走進中央的交互作用區。向下捲動靠近，或直接選擇探索步驟。",
  prototype: "概念模型 · 為追求可視化，相對比例與實際有大偏差",
  scroll: "向下捲動探索",
  drag: "切換「自由探索」可旋轉與縮放",
  stageNavigation: "探索步驟",
  controls: "場景控制",
  reset: "重設視角",
  labels: "元件標籤",
  pause: "暫停場動畫",
  resume: "播放場動畫",
  explore: "自由探索",
  followScroll: "跟隨捲動",
  exploreHint: "拖曳旋轉 · 雙指或滾輪縮放。選擇「跟隨捲動」返回導覽。",
  scrollHint: "鏡頭跟隨頁面捲動；往回捲動即可反向探索。",
  previous: "上一步",
  next: "下一步",
  loading: "正在準備 3D 實驗架設…",
  unavailable:
    "此瀏覽器無法呈現 3D。仍可透過模型靜態預覽探索七個步驟與儀器介紹。",
  lost: "3D 連線中斷，模型靜態預覽仍可使用。",
  retry: "重新載入 3D",
  staticPreview: "概念架設的靜態模型預覽",
  annotationGroup: "器材標籤",
  partNavigation: "探索器材",
  selected: "目前元件",
  field: "微波場",
  magnon: "YIG 磁振子模態",
  energyLabel: "微波場與集體自旋模態之間理想化、定性的交換示意。",
  schematic: "配置參考 · 並非所有實驗架設",
  explodedNote: "教學拆解視圖 · 非正常操作狀態",
  overviewTitle: "完整實驗架設",
  overviewBody:
    "上方兩台 DC 各以黑色線連接一組線圈；儀器正面朝向電磁鐵。VNA 接頭抬高，藍色線由支撐環承托並平順下降；右側線從裝置背後繞出，保留前方視線。小型 YIG 位於波導前後正中央，波導放在與下磁片近乎同高的黃色圓形托模上。",
  magnetTitle: "走進磁極間隙",
  magnetBody:
    "中央兩個小型圓形磁極端面相向而立。細節視角中的柔和磁力線呈現間隙內的偏置磁場與邊緣擴散，亮暗漸層勾勒它們的空間關係。",
  assemblyTitle: "中央實驗區",
  assemblyBody:
    "小型 YIG 位於開窗固定片中，白色短桿與溝槽座固定在金屬片下側。波導直接放在下磁極的黃色圓帽上，移動光流沿左側藍線、中央導體與右側藍線傳遞；可用暫停控制停住觀察。",
  explodedTitle: "展開組裝關係",
  explodedBody:
    "平滑磁極向上下分離，展示開窗固定片、白色短桿、波導與黃色托模的相對位置。此教學拆解保留 YIG 的固定關係。",
  yigTitle: "YIG 小球特寫",
  yigBody:
    "白色固定桿抓住深色 YIG，小球靠近中央導體上方。小球與波導的微小間距、固定結構比例均為示意，非量測規格。",
  couplingTitle: "透過共用波導的交互作用",
  couplingBody:
    "概念示意：共振光子模態 a 與磁振子模態 m 之間有相干耦合 J；兩者都漏到同一條行波（κ、γ），因而多了外部損耗與耗散耦合 Γ = √κγ。β、α 為各自的內部損耗。",
  holderTitle: "YIG 固定座",
  holderBody:
    "扁平金屬片以螺絲與墊片固定在載物台光學板上。小型 YIG 位於末端開窗，白色短桿、溝槽轉接座與固定帶安裝在金屬片下側。",
  frameTitle: "實驗平台",
  frameBody:
    "光學平台與開槽側板承載電磁鐵，上方導螺桿與導桿調整上磁極。圓形列印托模罩住下磁極，頂面直接承載波導；獨立載物台定位 YIG。",
  magnetPartTitle: "電磁鐵外殼",
  magnetPartBody:
    "上下外殼包覆磁極組件，中央為相向的平滑圓形端面。上下線圈各由一台 DC 電源供應，因此一台電磁鐵使用兩台 DC；藍色線為 VNA 微波線。",
  upperPoleTitle: "上磁極端面",
  upperPoleBody: "圓形金屬磁極面朝下，指向中央實驗間隙。",
  lowerPoleTitle: "下磁極端面",
  lowerPoleBody: "下方圓形磁極面朝上，與上磁極端面相向。",
  waveguideTitle: "平面微波波導",
  waveguideBody:
    "金色中央導體與兩側接地區保留絕緣間隙，板子直接放在罩住下磁極的圓形列印托模上。放大時可看見訊號從左側藍線經過波導，再沿右側藍線傳出。",
  yigPartTitle: "YIG 球",
  yigPartBody:
    "單顆深色反光的釔鐵石榴石小球，由白色桿固定於相向磁極間、波導中央導體的上方。",
  conclusionKicker: "下一步，走向量子",
  conclusionTitle: "用這個平台，邁向量子實驗。",
  conclusionBody:
    "我們的目標是利用可控制的微波–磁振子交互作用，建立量子實驗的基礎，進一步探索量子態的準備、操控與讀出。",
  conclusionNote:
    "這個原型介紹器材與交互作用概念；量子操作條件、實驗程序及證據將由實際實驗確立。",
  thesisLabel: "深入理解物理",
  thesisTitle:
    "Design of cavity magnonic devices based on the dynamics of cavity magnon polaritons",
  thesisMeta: "Jinwei Rao · 博士論文 · University of Manitoba · 2021",
  thesisAction: "閱讀博士論文",
  thesisNote: "提供腔磁振子物理的背景閱讀。",
  openSetup: "探索互動實驗架設",
  renderAlt: "電磁鐵、平面波導與 YIG 組件的概念 3D 模型渲染",
  motionNote: "已啟用減少動態效果，可使用步驟按鈕逐一查看。",
} as const;
export default setup;
