import {readFileSync} from "node:fs";
import {decode,encode,withOrdinaryQuantity,denominationIndex} from "./item-record.ts";
const v=JSON.parse(readFileSync(process.argv[2],"utf8"));let count=0;
const check=(ok:boolean)=>{if(!ok)throw new Error("vector mismatch");count++;};
const hex=(b:Uint8Array)=>Buffer.from(b).toString("hex");
for(const x of v.records)check(hex(encode(decode(Buffer.from(x.hex,"hex"))))===x.roundtrip);
for(const x of v.quantities){
    let actual:string|null=null;
    try{actual=hex(encode(withOrdinaryQuantity(decode(Buffer.from(x.hex,"hex")),x.quantity,x.limit,x.eligible)));}
    catch(e){if(!(e instanceof RangeError))throw e;}
    check(actual===x.expected);
}
const lookup=denominationIndex(v.denominations);
for(const x of v.queries){
    let actual:number|null=null;try{actual=lookup(x.unit,x.amount);}catch(e){if(!(e instanceof RangeError))throw e;}
    check(actual===x.item_id);
}
console.log("TypeScript vectors passed:",count);

if(process.argv[3]){
    const {encodeRemake}=await import("./remake-codec.ts");
    const rv=JSON.parse(readFileSync(process.argv[3],"utf8"));let passed=0;
    for(const v of rv){
        let actual:number|null=null;
        try{actual=encodeRemake(v.word,v.mode,v.value,v.count,v.cap,v.eligible,v.special);}catch(e){if(!(e instanceof RangeError))throw e;}
        if(actual!==v.expected)throw new Error("remake vector mismatch");passed++;
    }
    console.log("TypeScript remake vectors passed:",passed);
}
