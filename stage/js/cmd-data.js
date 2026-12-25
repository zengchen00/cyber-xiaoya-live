/* ══ 快捷指令·数据层: 出厂分组 CMD_GROUPS + 本浏览器自定义(localStorage) + 标签映射 ══
   纯数据/逻辑, 不碰 DOM(cmds.js 负责渲染)。被 cmds.js / choreo.js / random.js 共用。
   自定义只存 localStorage `s2s.stage.cmdEdits`, 不动源码里的 CMD_GROUPS、也不改动作库。
   历史备注(原单文件时代):
   2026-10-12 重构: 8 组→4 组, 语义去重, chip 支持短标签≠发送文本 [label,cmd]
   (发送文本=库内动作原名, 保证精确命中)。
   2026-10-12 定位纠偏: 动作库=待机动作库(连线后 Vidu 让人物自然做小动作), 不是指令容器
   → 自建库只留拟人化动作, 吃喝/拿出/外表等表演类一律不入库, 命令通道直发。 */

export const CMD_GROUPS = [
  // 2026-10-18 按全量统计（24 场 / 34.6 万条弹幕）重排：高频组在前，「拿出X」道具类整体挪到最后
  ["🍉 吃喝", ["吃西瓜","吃榴莲","吃棒棒糖","吃雪糕","吃苹果","吃汉堡","吃薯条","吃饺子","吃小龙虾","喝可乐","嗑瓜子","吃泡面","吃葡萄","喝奶茶"]],
  ["💇 动作外表", ["双马尾",["头发别到耳后","别头发"],"高马尾","扎丸子头","甩头发","戴上蝴蝶结发夹","编辫子","反戴棒球帽","绕头发","拿出墨镜戴上","涂口红"]],
  ["🎭 拟人化动作", [
    // ① 实测高频（2026-10-18 按真实触发次数排序：对镜头比心119 / 麦克风唱歌72 / 凑近眨眼比耶61 /
    //    双马尾53 / 高马尾51 / 凑近看弹幕49 / 别头发48 / 轻轻地跳舞47 / 歪头笑46 / 求抱抱30）
    ["比心","对镜头比心"],"拿出麦克风唱歌","凑近眨眼比耶","双马尾","高马尾","凑近看弹幕",
    ["头发别到耳后","别头发"],"轻轻地跳舞","歪头笑","张开双臂求抱抱",
    // ①b 原本点名、数据中等的（保留在手边）
    "俏皮敬礼","冲镜头挥手","假哭擦泪","咬指甲紧张","捧脸杀","甩头发",
    // ② 新增批次(2026-10-16 三条 + 10-15 三条 + 10-14 十九条; 见 tools/actions-batch-拟人化*.json)
    "撒娇八连","拿出琵琶","戴上红色凤冠",
    "凑近比耶害羞","穿东北花棉袄","挤眉弄眼做鬼脸",
    "戳脸颊卖萌","对手指害羞","摸耳垂害羞","对镜头竖大拇指","双手合十道谢","手背擦汗松口气",
    "抚摸肩颈","双手投降卖萌","对镜头画一颗心","戳屏幕逗观众","认真整理衣领","拍额头恍然大悟",
    "手指点下巴思考","食指竖唇边安静","摊手耸肩无奈","向后靠椅背放松","数手指比数字",
    // ③ 其余(用户未点名; 2026-10-16 按用户要求去掉"轻轻点头/掩面害羞"；
    //    同日按用户实测反馈删"对镜头勾手邀请/抱臂打冷颤/捂嘴小哈欠/鼓腮嘟嘴/学猫伸爪"，
    //    "抱臂打冷颤"→重建为"抚摸肩颈"，"假装生气"描述改为双手叉腰+凑近镜头+手指点镜头
    //    ⚠ 2026-10-18: "轻轻地跳舞"/"张开双臂求抱抱" 已提到 ①，此处去重)
    // 🚫 2026-10-20 用户要求: "站起来"已从面板移除(黑名单见 tools/dm-filter.json block_commands)
    "转一圈","小伸懒腰","加油打气","拍手叫好",
    "点关注","举牌应援","打个响指","飞吻",["靠近镜头wink","眨单眼"],"捂嘴偷笑",
    // "吐舌头卖萌"保留在手边: 观众弹幕触发的会被黑名单(auto_only_words)拦, 自己手点/打字照常执行
    "吐舌头卖萌",
    "假装生气","比枪发射爱心","凑近亲镜头","拉钩钩","托腮发呆","困意揉眼",
    // 🆕 2026-10-20 用户给的英文动作 id 批(逐个手动测试中): [显示名(精简中文), 下发命令(原样英文)]
    ["鬼脸","akanbe"],["手框","finger frame"],["恶魔角","horns pose"],["圈圆","o arms"],
    ["飞机手","airplane arms"],["握拳","hands clasped in delight"],["大小姐","ojou-sama pose"],
    ["叉腰","hand on hip"],["双叉腰","hands on hips"],["别发","tucking hair"],
    ["挡光","hand near forehead"],["摊手","palms up"],["叠手","hands folded in lap"],
    ["抚心","hand over heart"],["捧脸","cupping own cheek"],["托腮","hand supporting chin"],
    ["低头","looking down"],["前倾","leaning forward"],["秀肌","flexing"],
  ]],
  // 🖐 手势（2026-10-30 用户要求单独成组）: 手部动作 + 结印，显示中文 / 下发原英文 id
  ["🖐 手势", [
    ["瓦肯礼","vulcanSalute"], ["加油握拳","ganbaru pose"], ["拱手礼","palmFistGreeting"], ["摇滚礼","rockOn"],
    ["猫爪","paw pose"], ["爪子","claw pose"], ["九字印","kuji-in"], ["狐影手印","fox_shadow_puppet"],
    ["打响指","finger_snap"], ["指尖相触","finger_touching"], ["挠头","scratching_head"], ["子鼠印","rat_seal"],
    ["丑牛印","ox_seal"], ["寅虎印","tiger_seal"], ["卯兔印","hare_seal"], ["辰龙印","dragon_seal"],
    ["巳蛇印","snake_seal"], ["午马印","horse_seal"], ["未羊印","ram_seal"], ["申猴印","monkey_seal"],
    ["酉鸡印","bird_seal"], ["戌狗印","dog_seal"], ["亥猪印","boar_seal"], ["流动结印","weaving_hand_seals"],
    ["高速结印","rapid_hand_seals"], ["单手结印","one_hand_seal"], ["封印术印","fuuinjutsu_seal"],
  ]],
  // 🎁 拿出：2026-10-20 用户拍板精简到 8 个高频道具（其余不再占面板，交给弹幕/T2 自动生成）
  //    动作库里的 32 个道具动作仍然在，弹幕说“拿出乌龟”照样能被 T0/T2 触发，只是手点面板不再铺满
  ["🎁 拿出（常用 8 个 · 其余交给模型自动生成）", ["拿出哆啦A梦","拿出奥特曼玩偶","拿出皮卡丘玩偶","拿出一束花","拿出小蛋糕","拿出手机自拍","拿出一只猫","拿出一只小狗"]],
];

// 🏷 英文动作 id → 极短中文标签(2026-10-20 用户要求: 手动加的动作改成一两个字, 直播时一眼找到)
// 只改**显示名**, 发送给 Vidu 的仍是原 id(cmd 不变)。本地在编辑模式下双击 chip 还能再改自己的。
export const CMD_LABELS = {
  fingerHeart: "比心", okSign: "OK", palmFistGreeting: "抱拳", pawPose: "猫爪",
  rabbitPose: "兔耳", threeFingerSalute: "三指", doubleV: "双V", rockOn: "摇滚",
  "hand-over-heart": "捂心", "vulcan salute": "瓦肯", "peace sign": "剪刀手",
  thumbsUp: "点赞", thumbsup: "点赞", clap: "鼓掌", wave: "挥手", salute: "敬礼",
  shrug: "耸肩", think: "思考", namaste: "合十", fist: "握拳", pointUp: "指上",
  heartHands: "比心手", fingerGun: "手枪手", micDrop: "丢麦", dab: "Dab", ok: "OK",
  smile: "微笑", wink: "眨眼", nod: "点头", shakeHead: "摇头", laugh: "笑",
  cry: "哭", surprise: "惊讶", shy: "害羞", angry: "生气", dance: "跳舞",
};
export const CMD_EDITS = (()=>{ try{ return JSON.parse(localStorage.getItem("s2s.stage.cmdEdits") || "{}") || {}; }catch(e){ return {}; } })();

/* 保存回调: cmds.js 注册 cmdFlashSaved(提示条闪一下"已自动保存") —— 数据层不碰 DOM */
let saveHook = null;
export function onCmdEditsSaved(fn){ saveHook = fn; }
export function cmdSaveEdits(){
  try{ localStorage.setItem("s2s.stage.cmdEdits", JSON.stringify(CMD_EDITS)); }catch(e){}
  if (saveHook) saveHook();
}
export function cmdStats(){
  const gs = Object.keys(CMD_EDITS);
  let rm = 0, ad = 0, od = 0;
  for (const g of gs){
    const e = CMD_EDITS[g] || {};
    rm += (e.removed || []).length; ad += (e.added || []).length;
    if ((e.order || []).length) od++;
  }
  return { groups: gs.length, removed: rm, added: ad, reordered: od };
}
// 英文 id 的常见词根(用于自动生成短中文名; 只影响显示)
const CMD_WORDS = {
  heart: "心", hand: "手", hands: "手", fist: "拳", palm: "掌", greeting: "礼",
  sign: "势", pose: "姿", rabbit: "兔", paw: "爪", finger: "指", fingers: "指",
  three: "三", two: "二", one: "一", double: "双", v: "V", salute: "礼",
  vulcan: "瓦肯", rock: "摇滚", wave: "挥", point: "指", up: "上", down: "下",
  thumbs: "拇", clap: "掌", think: "思", nod: "点", shake: "摇", head: "头",
  smile: "笑", laugh: "笑", cry: "哭", shy: "羞", angry: "怒", dance: "舞",
  own: "", in: "", on: "", hair: "发", face: "脸", eyes: "眼", wink: "眨眼",
  ok: "OK", fingerheart: "比心", hug: "抱", kiss: "亲", love: "爱",
};
function cmdAutoLabel(id){
  const raw = String(id || "");
  const parts = raw.replace(/([a-z0-9])([A-Z])/g, "$1 $2").split(/[\s\-_]+/).filter(Boolean);
  let out = "";
  for (const w of parts){
    const cn = CMD_WORDS[w.toLowerCase()];
    if (cn) out += cn;                 // 只拼中文; 不认识的英文词不参与(避免出现"手in"这种)
    if (out.length >= 3) break;
  }
  if (out) return out.slice(0, 3);
  return String(raw).replace(/[_\-]/g, " ").slice(0, 6);   // 全是不认识的词 → 原样取前 6 字
}
export function cmdLabelFor(title, cmd, fallback){
  const e = CMD_EDITS[title] || {};
  const custom = (e.labels || {})[cmd];
  if (custom) return custom;
  // ⚠ 顺序: 自定义改名 > **组里手写的 label**(中文短名) > 内置映射 > 英文自动拼 > 原名
  if (fallback && fallback !== cmd) return fallback;
  if (CMD_LABELS[cmd]) return CMD_LABELS[cmd];
  // 未收录的英文 id: 自动拼一个短中文(只影响显示, 发送仍是原 id)
  if (/^[A-Za-z0-9\s\-_]+$/.test(String(cmd)) && !/[\u4e00-\u9fff]/.test(String(cmd))){
    return cmdAutoLabel(cmd);
  }
  return fallback || cmd;
}
export function cmdSetLabel(title, cmd, label){
  const e = (CMD_EDITS[title] || (CMD_EDITS[title] = {}));
  const m = e.labels || (e.labels = {});
  if (label) m[cmd] = label; else delete m[cmd];
  cmdSaveEdits();
}
export function cmdDefaults(title){
  const g = CMD_GROUPS.find(x => x[0] === title);
  return g ? g[1].map(c => Array.isArray(c) ? { label: c[0], cmd: c[1] } : { label: c, cmd: c }) : [];
}
export function cmdLabelOf(cmd){
  for (const [title, list] of CMD_GROUPS){
    for (const c of list){
      const it = Array.isArray(c) ? { label: c[0], cmd: c[1] } : { label: c, cmd: c };
      if (it.cmd === cmd) return it.label;
    }
  }
  return cmd;
}
function cmdAddedList(title){
  return ((CMD_EDITS[title] || {}).added || []).map(x => typeof x === "string" ? { label: cmdLabelOf(x), cmd: x } : { label: x.label || x.cmd, cmd: x.cmd });
}
// 本组"候选全集" = 出厂项 + 别组移进来/新建的项
function cmdAllItems(title){
  const items = cmdDefaults(title).slice();
  for (const it of cmdAddedList(title)) if (it.cmd && !items.some(y => y.cmd === it.cmd)) items.push(it);
  return items;
}
export function cmdEffective(title){
  const items = cmdAllItems(title), e = CMD_EDITS[title] || {};
  const removed = new Set(e.removed || []);
  const left = new Map(items.map(x => [x.cmd, x]));
  const out = [];
  for (const c of (e.order || [])) if (left.has(c) && !removed.has(c)){ out.push(left.get(c)); left.delete(c); }
  for (const x of items) if (left.has(x.cmd) && !removed.has(x.cmd)){ out.push(x); left.delete(x.cmd); }
  return out;
}
export function cmdRemovedList(title){ return ((CMD_EDITS[title] || {}).removed || []).filter(Boolean); }
export function cmdSetOrder(title, order){ (CMD_EDITS[title] || (CMD_EDITS[title] = {})).order = order; cmdSaveEdits(); }
export function cmdRemove(title, cmd){
  const e = (CMD_EDITS[title] || (CMD_EDITS[title] = {}));
  // 新建/移进来的项 → 直接从 added 里拿掉(彻底删); 出厂项 → 进"已隐藏"可恢复
  const inAdded = (e.added || []).some(x => (typeof x === "string" ? x : x.cmd) === cmd);
  if (inAdded){
    e.added = (e.added || []).filter(x => (typeof x === "string" ? x : x.cmd) !== cmd);
    e.order = (e.order || []).filter(x => x !== cmd);
  } else {
    const s = new Set(e.removed || []); s.add(cmd); e.removed = [...s];
  }
  cmdSaveEdits();
}
export function cmdRestore(title, cmd){
  const e = (CMD_EDITS[title] || (CMD_EDITS[title] = {}));
  e.removed = (e.removed || []).filter(x => x !== cmd); cmdSaveEdits();
}
export function cmdResetGroup(title){ delete CMD_EDITS[title]; cmdSaveEdits(); }
// 跨组移动: 从源组的"显示/隐藏/追加"三处都摘掉, 放进目标组的 added
export function cmdMoveTo(srcGroup, dstGroup, cmd, orderArr){
  if (!srcGroup || !dstGroup || srcGroup === dstGroup || !cmd) return false;
  const eS = (CMD_EDITS[srcGroup] || (CMD_EDITS[srcGroup] = {}));
  eS.added = (eS.added || []).filter(x => (typeof x === "string" ? x : x.cmd) !== cmd);
  eS.order = (eS.order || []).filter(x => x !== cmd);
  const sRem = new Set(eS.removed || []); sRem.add(cmd); eS.removed = [...sRem];
  const eD = (CMD_EDITS[dstGroup] || (CMD_EDITS[dstGroup] = {}));
  const ad = eD.added || [];
  if (!ad.some(x => (typeof x === "string" ? x : x.cmd) === cmd)) ad.push({ label: cmdLabelOf(cmd), cmd });
  eD.added = ad;
  eD.removed = (eD.removed || []).filter(x => x !== cmd);
  if (orderArr) eD.order = orderArr;
  cmdSaveEdits();
  return true;
}
// 新建一条自定义动作(原样发给 Vidu, 和"直发输入框"同一条通道)
export function cmdAddNew(title, text){
  const t = (text || "").trim(); if (!t) return false;
  const e = (CMD_EDITS[title] || (CMD_EDITS[title] = {}));
  const ad = e.added || [];
  if (!ad.some(x => (typeof x === "string" ? x : x.cmd) === t)) ad.push({ label: t, cmd: t });
  e.added = ad;
  e.removed = (e.removed || []).filter(x => x !== t);
  // ⚠ 不能只往 order 里塞一条: order 优先渲染, 那样新项会跑到最前面 →
  //   先把"当前可见顺序"整体固化, 再把新项追加到末尾(想往前拖就行)
  const cur = cmdEffective(title).map(x => x.cmd).filter(x => x !== t);
  e.order = [...cur, t];
  cmdSaveEdits();
  return true;
}
