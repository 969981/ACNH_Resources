import assert from 'node:assert/strict';
import {CatalogClient,CatalogError,assessItemListing,assessVillagerListing,locales} from './dist/index.js';
const api=new CatalogClient(process.env.CATALOG_URL??'http://127.0.0.1:8765');
const m=await api.meta();assert.equal(m.counts.item,11178);
let total=0,drafts=0,blocked=0,auto=0,live=0,orders=0;
for await(const i of api.allItems()){
 const p=assessItemListing(i);total++;drafts+=Number(p.catalog_draft_allowed);blocked+=Number(!p.catalog_draft_allowed);auto+=Number(p.auto_delivery_allowed);live+=Number(p.storefront_publish_allowed);orders+=Number(p.order_acceptance_allowed);
 assert.equal(p.encyclopedia_visible,true);assert.equal(i.can_auto_deliver,null);
 if(i.web_category_candidate==='internal')assert.equal(p.catalog_draft_allowed,false);
 // Even a forged/optimistic catalog field alone must not authorize an order.
 assert.equal(assessItemListing({...i,can_auto_deliver:1,delivery_status:'verified_allowed'}).auto_delivery_allowed,false);
}
assert.deepEqual({total,drafts,blocked,auto,live,orders},{total:11178,drafts:10724,blocked:454,auto:0,live:0,orders:0});
let villagers=0,villagerDrafts=0;
for(let after=-1;;){
 const p=await api.villagers({after_id:after,limit:100});
 for(const v of p.items){villagers++;const decision=assessVillagerListing(v);villagerDrafts+=Number(decision.catalog_draft_allowed);assert.equal(decision.auto_delivery_allowed,false);const d=await api.villager(v.id);assert.equal(d.images.length,4);assert.equal(d.recruitment_contexts.length,5)}
 if(p.next_after_id===null)break;assert(p.next_after_id>after);after=p.next_after_id;
}
assert.equal(villagers,417);assert.equal(villagerDrafts,407);
for(const locale of locales)assert.equal((await api.items({locale,limit:1})).items.length,1);
for(const [collaboration,n] of Object.entries({sanrio:79,mario:33,lego:20,zelda:28,splatoon:28,pocket_camp:11}))assert.equal((await api.items({collaboration,limit:100})).items.length,n);
const first=(await api.items({limit:1})).items[0];assert.equal((await api.item(first.id)).contexts.length,6);
assert.throws(()=>api.items({limit:101}),RangeError);
await assert.rejects(api.item(65535),e=>e instanceof CatalogError&&e.status===404);
console.log(JSON.stringify({total,drafts,blocked,auto,live,orders,villagers,villagerDrafts,locales:locales.length,version:'v1-preview'}));
