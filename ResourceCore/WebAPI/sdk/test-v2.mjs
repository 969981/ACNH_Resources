import assert from 'node:assert/strict';
import {CatalogClient,CatalogError,locales} from './dist/index.js';
const api=new CatalogClient(process.env.CATALOG_URL??'http://127.0.0.1:8765');
const meta=await api.villagerV2Meta();assert.equal(meta.villagers,417);
let total=0;
for(let after=-1;;){
 const p=await api.villagersV2({after_id:after,limit:100});
 for(const v of p.items){total++;const d=await api.villagerV2(v.id);assert.equal(d.id,v.id);assert.equal(d.locales.length,14);assert.equal(d.default_items.length,6);assert.equal(d.preferences.length,6);assert.equal(d.can_adopt,null);if(meta.room_items_available){assert(d.house.music_item_id!==null);assert(d.room_items.some(x=>x.role==='room_music'&&x.item_id===d.house.music_item_id))}else{assert.equal(d.house.music_item_id,null);assert.equal(d.room_items.length,0)};if(meta.room_items_available&&meta.motto_available){assert(d.motto);assert(d.locales.every(x=>x.motto))}}
 if(p.next_after_id===null)break;assert(p.next_after_id>after);after=p.next_after_id;
}
assert.equal(total,417);
for(const loc of locales){const p=await api.villagersV2({locale:loc,limit:1});assert.equal(p.items[0].locale,loc)}
for(const [key,count] of Object.entries({sanrio:6,zelda:2,splatoon:2})){assert.equal((await api.villagersV2({collaboration:key})).items.length,count)}
assert((await api.villagersV2({species:'cat'})).items.every(v=>v.species_code==='cat'));
assert((await api.villagersV2({looks:'boy_snobby'})).items.every(v=>v.looks_key==='boy_snobby'));
assert.throws(()=>api.villagersV2({style_raw:7}),RangeError);
await assert.rejects(api.villagerV2(65535),e=>e instanceof CatalogError&&e.status===404);
assert.equal((await api.villagers({limit:1})).items.length,1);
console.log(JSON.stringify({villagers:total,locales:locales.length,v1_compatibility:true,motto_available:meta.motto_available,runtime_verified:false}));
