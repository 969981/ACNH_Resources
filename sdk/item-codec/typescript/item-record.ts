export type ItemRecord = Readonly<{itemId:number;flag2:number;flag3:number;freeParam:number}>;
const limits=new Set([3,5,10,30,50,99]);
function uint(n:number,max:number){if(!Number.isInteger(n)||n<0||n>max)throw new RangeError("unsigned field");}
export function decode(data:Uint8Array):ItemRecord{
    if(data.length!==8)throw new RangeError("record length");
    const d=new DataView(data.buffer,data.byteOffset,8);
    return {itemId:d.getUint16(0,true),flag2:d.getUint8(2),flag3:d.getUint8(3),freeParam:d.getUint32(4,true)};
}
export function encode(r:ItemRecord):Uint8Array{
    uint(r.itemId,65535);uint(r.flag2,255);uint(r.flag3,255);uint(r.freeParam,4294967295);
    const b=new Uint8Array(8),d=new DataView(b.buffer);
    d.setUint16(0,r.itemId,true);d.setUint8(2,r.flag2);d.setUint8(3,r.flag3);d.setUint32(4,r.freeParam,true);return b;
}
export function ordinaryQuantity(r:ItemRecord,limit:number,eligible=false):number{
    if(eligible!==true||r.itemId===65534||!limits.has(limit))throw new RangeError("ordinary eligibility");
    const q=(r.freeParam&255)+1;if(q>limit)throw new RangeError("encoded quantity");return q;
}
export function withOrdinaryQuantity(r:ItemRecord,q:number,limit:number,eligible=false):ItemRecord{
    ordinaryQuantity(r,limit,eligible);if(!Number.isInteger(q)||q<1||q>limit)throw new RangeError("quantity");
    return {...r,freeParam:((r.freeParam&0xffffff00)|(q-1))>>>0};
}
export type Denomination=Readonly<{unit:string;amount:number;item_id:number}>;
export function denominationIndex(rows:Denomination[]){
    const m=new Map<string,number>();
    for(const r of rows){
        const k=r.unit+":"+r.amount;
        if(!["bell","turnip"].includes(r.unit)||!Number.isInteger(r.amount)||r.amount<=0||m.has(k))throw new RangeError("denomination");
        uint(r.item_id,65535);m.set(k,r.item_id);
    }
    return (unit:string,amount:number):number=>{
        if(!Number.isInteger(amount))throw new RangeError("amount");
        const id=m.get(unit+":"+amount);if(id===undefined)throw new RangeError("unknown denomination");return id;
    };
}
