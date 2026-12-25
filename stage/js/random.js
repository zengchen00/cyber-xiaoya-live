/* ══ 🎲 拟人化「随机表演」(2026-10-16 用户点单) ══
   UI 挂在快捷指令面板「🎭 拟人化动作」组标题行(cmds.js 渲染) + 顶栏 #rndBadge。
   点开后按固定间隔从该组挑一条直发 Vidu(走 /api/cmd silent=true, 与手点同通道),
   **越靠前的被选中概率越高**: 强=1/排名 · 中=1/√排名 · 均等=等概率。
   纯前端功能(桥零改动); **运行状态不持久化** —— 刷新页面即关闭(防意外自动点)。
   注意: 桥侧有动作最小间隔(action_gap_s 4s / 唱歌中 6s), 间隔选得比它短会被合并。
   离线验证: node tools/test_rnd_pick.mjs(加权抽样 2 万次)。 */
import { $, toast, state } from "./core.js";
import { sendCmdText, flashChip } from "./chat.js";
import { trAdd } from "./transcript.js";

export const RND = {
  on:false, every:10, bias:"strong", timer:null, tick:null, nextAt:0, pool:[], last:"",
  load(){ try{
    const e = parseInt(localStorage.getItem("s2s.stage.rndEvery") || "", 10);
    if (e >= 4 && e <= 180) this.every = e;
    const b = localStorage.getItem("s2s.stage.rndBias");
    if (b === "soft" || b === "flat" || b === "strong") this.bias = b;
  }catch(e){} },
  save(){ try{
    localStorage.setItem("s2s.stage.rndEvery", String(this.every));
    localStorage.setItem("s2s.stage.rndBias", this.bias);
  }catch(e){} },
  weight(rank){ return this.bias === "flat" ? 1 : (this.bias === "soft" ? 1/Math.sqrt(rank) : 1/rank); },
  biasName(){ return this.bias === "flat" ? "均等" : (this.bias === "soft" ? "中等偏好" : "越前越常出"); },
  pick(){                     // 加权抽取(排名从 1 开始); 上一次那条直接剔出候选 → 绝不连着做同一条
    const all = this.pool; if (!all.length) return "";
    const pool = (all.length > 1 && this.last) ? all.filter(c => c !== this.last) : all;
    let total = 0; for (let i = 0; i < pool.length; i++) total += this.weight(this.rankOf(pool[i]) + 1);
    let r = Math.random() * total;
    for (let i = 0; i < pool.length; i++){
      r -= this.weight(this.rankOf(pool[i]) + 1);
      if (r <= 0){ this.last = pool[i]; return pool[i]; }
    }
    this.last = pool[pool.length - 1]; return this.last;
  },
  rankOf(cmd){ return this.pool.indexOf(cmd); },   // 用**原始排名**算权重(剔掉那条不影响别人的优先级)
  async fire(){
    const cmd = this.pick(); if (!cmd) return;
    const r = await sendCmdText(cmd, true);      // silent: 不写字幕/不亮特效/不计 Top10(用户 2026-10-17)
    if (r === false){ this.stop(); toast("随机表演已停（未连线或发送失败）", true); return; }
    flashChip(cmd, r);
    this.nextAt = Date.now() + this.every * 1000;
    this.sync();
  },
  start(){
    if (this.on) return;
    if (!state.liveId){ toast("先连线再开随机表演", true); return; }
    if (!this.pool.length){ toast("拟人化动作列表为空", true); return; }
    this.on = true; this.last = ""; this.nextAt = Date.now() + this.every * 1000;
    this.timer = setInterval(()=>{ this.nextAt = Date.now() + this.every * 1000; this.fire(); },
                             this.every * 1000);
    this.tick = setInterval(()=>this.sync(), 500);
    this.sync();
    trAdd("sys", `🎲 随机表演开始：每 ${this.every}s 从拟人化动作(${this.pool.length} 条)里挑一条 · 权重=${this.biasName()}`);
  },
  stop(){
    if (!this.on) return;
    this.on = false;
    if (this.timer) clearInterval(this.timer);
    if (this.tick) clearInterval(this.tick);
    this.timer = this.tick = null;
    this.sync();
    trAdd("sys", "🎲 随机表演已停");
  },
  sync(){
    const btn = $("rndBtn"), sel = $("rndEvery"), bs = $("rndBias"), badge = $("rndBadge");
    if (sel && document.activeElement !== sel) sel.value = String(this.every);
    if (bs && document.activeElement !== bs) bs.value = this.bias;
    const left = Math.max(0, Math.ceil((this.nextAt - Date.now()) / 1000));
    if (btn){
      btn.classList.toggle("on", this.on);
      btn.textContent = this.on ? `⏹ 随机中 · ${left}s` : "🎲 随机表演";
      btn.title = this.on ? "点击停止随机表演"
                          : `按「${this.biasName()}」的权重, 从本组里随机挑一条执行`;
    }
    if (badge){
      badge.style.display = this.on ? "" : "none";
      if (this.on) badge.textContent = `🎲 随机表演 ${this.every}s · 下一个 ${left}s ✕`;
    }
  },
};

export function initRandom(){
  RND.load();
  $("rndBadge").addEventListener("click", ()=> RND.stop());   // 顶栏指示条点一下也能停(面板没开着时用)
}
