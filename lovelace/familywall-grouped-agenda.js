
class FamilywallGroupedAgenda extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.offset=0; this.events=[]; this.selected=new Set(); this.loaded=false;
  }
  setConfig(config) {
    this.config=config; this.selected=new Set(config.calendars.map(c=>c.entity));
    this.render(); if(this._hass) this.fetchEvents();
  }
  set hass(value) {
    this._hass=value;
    if(this.inner) this.inner.hass=value;
    if(!this.loaded && this.config) {this.loaded=true; this.fetchEvents();}
  }
  connectedCallback(){this.timer=setInterval(()=>{if(this._hass && !this.alternate && !this.shadowRoot.querySelector("dialog"))this.fetchEvents()},120000);}
  disconnectedCallback(){clearInterval(this.timer);}
  getCardSize(){return 5;}
  getLayoutOptions(){return {grid_columns:12,grid_rows:"auto"};}
  bounds() {
    const start=new Date(); start.setHours(0,0,0,0); start.setDate(start.getDate()+this.offset);
    const end=new Date(start); end.setDate(end.getDate()+(this.config.days_to_show||14));return [start,end];
  }
  async fetchEvents() {
    if(!this._hass||!this.config)return;
    const generation=(this.generation||0)+1;this.generation=generation;
    const [start,end]=this.bounds();
    try{
      const data=await Promise.all(this.config.calendars.map(async c=>({
        calendar:c,events:await this._hass.callApi("GET","calendars/"+c.entity+"?start="+encodeURIComponent(start.toISOString())+"&end="+encodeURIComponent(end.toISOString()))
      })));
      if(this.generation!==generation)return;
      const merged=new Map();
      for(const {calendar,events} of data)for(const e of events){
        const key=JSON.stringify([e.uid||e.summary,e.start,e.end,e.recurrence_id||""]);
        if(!merged.has(key))merged.set(key,{...e,people:[]});
        merged.get(key).people.push(calendar);
      }
      this.events=[...merged.values()].sort((a,b)=>this.date(a.start)-this.date(b.start));this.error="";this.render();
    }catch(e){if(this.generation===generation){this.error="Impossible de charger l’agenda. Réessayer.";this.render();}}
  }
  date(v){if(typeof v==="string")return new Date(v.length===10?v+"T00:00:00":v);return new Date(v.dateTime||v.date+"T00:00:00");}
  allDay(v){return typeof v==="string"?v.length===10:!!v.date;}
  format(d,options){return new Intl.DateTimeFormat("fr-FR",options).format(d);}
  node(tag,text,cls){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;}
  button(label,fn,cls){const b=this.node("button",label,cls);b.type="button";b.onclick=fn;return b;}
  pill(p){const n=this.node("span",null,"pill");const dot=this.node("span",null,"dot");dot.style.background=p.color;n.append(dot,this.node("span",p.name));return n;}
  async showAlternate(){
    this.alternate=true;this.render();
    const helpers=await window.loadCardHelpers();
    if(!this.alternate)return;
    this.inner=helpers.createCardElement(this.config.original);
    this.inner.hass=this._hass;this.shadowRoot.querySelector(".alternate").append(this.inner);
  }

  editEvent(event=null){
    if(this.shadowRoot.querySelector("dialog"))return;
    const dialog=this.node("dialog"),form=this.node("form");dialog.append(form);this.shadowRoot.append(dialog);
    form.append(this.node("h3",event?"Modifier le rendez-vous":"Nouveau rendez-vous"));
    const field=(label,type,value)=>{const l=this.node("label",label),i=document.createElement(type==="textarea"?"textarea":"input");if(type!=="textarea")i.type=type;i.value=value||"";l.append(i);form.append(l);return i;};
    const title=field("Titre","text",event?.summary);title.required=true;
    const allDay=field("Toute la journée","checkbox");allDay.checked=event?this.allDay(event.start):false;
    const now=new Date();now.setMinutes(0,0,0);now.setHours(now.getHours()+1);
    const local=d=>{const z=new Date(d.getTime()-d.getTimezoneOffset()*60000);return z.toISOString().slice(0,16);};
    const start=field("Début","datetime-local",local(event?this.date(event.start):now));
    const end=field("Fin","datetime-local",local(event?this.date(event.end):new Date(now.getTime()+3600000)));
    start.required=true;end.required=true;
    const changeType=()=>{for(const input of [start,end]){const value=input.value;input.type=allDay.checked?"date":"datetime-local";input.value=allDay.checked?value.slice(0,10):value.length===10?value+"T09:00":value;}};
    allDay.onchange=changeType;if(allDay.checked)changeType();
    const location=field("Lieu","text",event?.location),description=field("Description","textarea",event?.description);
    form.append(this.node("h4","Participants"));
    const checks=this.config.calendars.filter(p=>!p.entity.endsWith("toute_la_famille")).map(p=>{const l=this.node("label",null,"attendee");const c=document.createElement("input");c.type="checkbox";c.checked=event?event.people.some(x=>x.entity===p.entity):false;l.append(c,this.pill(p));form.append(l);return {p,c};});
    form.append(this.node("small","Aucune personne sélectionnée = toute la famille."));
    const status=this.node("div",null,"status");form.append(status);
    const buttons=this.node("div",null,"toolbar");form.append(buttons);
    const cancel=this.button("Annuler",()=>dialog.close());buttons.append(cancel);
    const save=this.button("Enregistrer",()=>{});save.type="submit";buttons.append(save);
    const stamp=(date,day)=>day?date+"T00:00:00Z":new Date(date).toISOString();
    const oldStart=event?this.date(event.start).toISOString():now.toISOString(),oldEnd=event?this.date(event.end).toISOString():new Date(now.getTime()+3600000).toISOString();
    const send=async action=>{
      if(action!=="delete"&&!form.reportValidity())return;
      if(action==="delete"&&!confirm("Supprimer définitivement ce rendez-vous de FamilyWall ?"))return;
      if(event&&!event.uid){status.textContent="Identifiant manquant. Actualisez le calendrier.";return;}
      let data={action,uid:event?.uid,old_start:oldStart,old_end:oldEnd,new_start:oldStart,new_end:oldEnd,attendees:[]};
      if(action!=="delete"){
        data={...data,summary:title.value,location:location.value,description:description.value,all_day:allDay.checked,attendees:checks.filter(x=>x.c.checked).map(x=>x.p.name),new_start:stamp(start.value,allDay.checked),new_end:stamp(end.value,allDay.checked)};
        if(new Date(data.new_end)<=new Date(data.new_start)){status.textContent="La fin doit être après le début.";return;}
      }
      save.disabled=true;cancel.disabled=true;if(remove)remove.disabled=true;status.textContent="Synchronisation avec FamilyWall…";
      try{
        const result=await this._hass.callWS({type:"call_service",domain:"familywall",service:"change_event",service_data:data,return_response:true});
        if(!result?.response?.confirmed)throw Error("Synchronisation non confirmée. Actualisez avant de réessayer.");
        dialog.close();await this.fetchEvents();
      }catch(err){status.textContent=err.message||"Erreur de synchronisation";save.disabled=false;cancel.disabled=false;if(remove)remove.disabled=false;}
    };
    const remove=event?this.button("Supprimer",()=>send("delete"),"danger"):null;if(remove)buttons.prepend(remove);
    form.onsubmit=e=>{e.preventDefault();send(event?"update":"create")};
    dialog.onclose=()=>dialog.remove();dialog.showModal();
  }
  render(){
    if(!this.config)return;
    const root=this.shadowRoot;root.replaceChildren();
    const style=this.node("style");style.textContent=`
      :host{display:block;color:var(--primary-text-color)}ha-card{padding:14px;box-sizing:border-box}
      .toolbar,.filters,.people{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
      .toolbar{justify-content:space-between;margin-bottom:12px}.nav{display:flex;gap:5px;align-items:center}
      button{font:inherit;color:var(--primary-text-color);background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:10px;padding:8px 10px;cursor:pointer}
      button:focus-visible{outline:2px solid var(--primary-color)}button[aria-pressed=false]{opacity:.45}
      .add-row{position:absolute;bottom:12px;right:14px;display:flex;justify-content:flex-end}.add-event{display:grid;place-items:center;box-sizing:border-box;background:transparent;color:var(--primary-text-color);border:0;padding:0;width:36px;height:36px;border-radius:8px;cursor:pointer}.add-event ha-icon{--mdc-icon-size:24px;display:block;width:24px;height:24px}.add-event:hover{background:var(--secondary-background-color)}.range{font-size:13px;font-weight:600}.filters{margin-bottom:14px;gap:5px}.filters button{padding:5px 8px}
      .pill{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;font-size:12px;line-height:20px}
      .dot{width:9px;height:9px;border-radius:50%;display:inline-block;flex:none}
      .day{font-size:13px;font-weight:700;color:var(--secondary-text-color);text-transform:capitalize;margin:14px 0 5px}
      .event{display:grid;grid-template-columns:74px minmax(0,1fr);gap:10px;padding:10px 0;border-top:1px solid var(--divider-color);cursor:pointer}
      .time{font-size:12px;color:var(--secondary-text-color);white-space:nowrap;padding-top:3px}
      .title{font-weight:600;font-size:15px;overflow-wrap:anywhere}.people{gap:6px 12px;margin-top:3px}
      .location,.details{color:var(--secondary-text-color);font-size:12px;margin-top:5px;white-space:pre-wrap;overflow-wrap:anywhere}
      .empty{color:var(--secondary-text-color);padding:16px 0;text-align:center}.alternate{margin-top:8px}
      dialog{width:min(440px,90vw);border:1px solid var(--divider-color);border-radius:16px;background:var(--card-background-color);color:var(--primary-text-color);padding:20px;box-sizing:border-box;max-height:85vh;overflow:auto}dialog::backdrop{background:#0007}form{display:flex;flex-direction:column;gap:10px}form h3,form h4{margin:0}form label{display:flex;flex-direction:column;gap:4px;font-size:13px}form .attendee{flex-direction:row;align-items:center}form input:not([type=checkbox]),form textarea{font:inherit;padding:8px;color:var(--primary-text-color);background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:6px}form input[type=checkbox]{align-self:flex-start}.danger{color:var(--error-color)}.status{font-size:13px}.edit-actions{margin-top:8px} @media(max-width:420px){ha-card{padding:10px}.event{grid-template-columns:63px minmax(0,1fr);gap:7px}.toolbar{gap:8px}}
    `;root.append(style);
    const card=this.node("ha-card");root.append(card);
    const toolbar=this.node("div",null,"toolbar");card.append(toolbar);
    if(this.alternate){
      toolbar.append(this.button("+",()=>this.editEvent(),"add-event"),this.button("← Agenda",()=>{this.alternate=false;this.inner=null;this.render();this.fetchEvents()}));
      card.append(this.node("div",null,"alternate"));return;
    }
    const nav=this.node("div",null,"nav");const [start,end]=this.bounds();const last=new Date(end);last.setDate(last.getDate()-1);
    nav.append(this.button("‹",()=>{this.offset-=this.config.days_to_show||14;this.events=[];this.render();this.fetchEvents()}),this.button("Aujourd’hui",()=>{this.offset=0;this.events=[];this.render();this.fetchEvents()}),this.button("›",()=>{this.offset+=this.config.days_to_show||14;this.events=[];this.render();this.fetchEvents()}));
    const addRow=this.node("div",null,"add-row");const addButton=this.button(null,()=>this.editEvent(),"add-event");const addIcon=document.createElement("ha-icon");addIcon.setAttribute("icon","mdi:plus");addButton.append(addIcon);addButton.title="Ajouter un rendez-vous";addButton.setAttribute("aria-label","Ajouter un rendez-vous");addRow.append(addButton);card.style.position="relative";card.style.paddingBottom="60px";card.append(addRow);toolbar.append(nav,this.node("span",this.format(start,{day:"numeric",month:"short"})+" – "+this.format(last,{day:"numeric",month:"short"}),"range"),this.button("Calendrier",()=>this.showAlternate()));
    const filters=this.node("div",null,"filters");card.append(filters);
    for(const p of this.config.calendars){const b=this.button(null,()=>{if(this.selected.has(p.entity))this.selected.delete(p.entity);else this.selected.add(p.entity);this.render()});b.append(this.pill(p));b.setAttribute("aria-pressed",this.selected.has(p.entity));filters.append(b);}
    if(this.error){card.append(this.button(this.error,()=>this.fetchEvents()));return;}
    const visible=this.events.filter(e=>e.people.some(p=>this.selected.has(p.entity)));
    if(!visible.length){card.append(this.node("div","Aucun rendez-vous sur cette période","empty"));return;}
    let current="";
    for(const e of visible){const begin=this.date(e.start),finish=this.date(e.end);const day=this.format(begin,{weekday:"long",day:"numeric",month:"long"});
      if(day!==current){card.append(this.node("div",day,"day"));current=day;}
      const row=this.node("div",null,"event");row.tabIndex=0;row.setAttribute("role","button");
      const time=this.allDay(e.start)?"Journée":this.format(begin,{hour:"2-digit",minute:"2-digit"});
      const body=this.node("div");body.append(this.node("div",e.summary||"Sans titre","title"));
      const people=this.node("div",null,"people");for(const p of e.people)people.append(this.pill(p));body.append(people);
      if(e.location)body.append(this.node("div",e.location,"location"));
      const details=this.node("div",this.format(finish,{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})+(e.description?"\n"+e.description:""),"details");details.hidden=true;body.append(details);
      const actions=this.node("div",null,"edit-actions");actions.append(this.button("Modifier",()=>this.editEvent(e)));details.append(actions);row.onclick=ev=>{if(!ev.target.closest("button"))details.hidden=!details.hidden;};row.onkeydown=ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();row.click()}};
      row.append(this.node("div",time,"time"),body);card.append(row);
    }
  }
}
customElements.define("familywall-grouped-agenda-v2",FamilywallGroupedAgenda);
