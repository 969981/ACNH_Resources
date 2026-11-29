export function decodeRemake(word:number){
    if(!Number.isInteger(word)||word<0||word>65535)throw new RangeError("word");
    return {selectorA:word&7,mode:(word>>>3)&3,value:(word>>>5)&255,upper:(word>>>13)&7};
}
export function encodeRemake(word:number,mode:number,value:number,countB:number,capability:number,eligible=false,special=false):number{
    decodeRemake(word);
    if(eligible!==true||![mode,value,countB,capability].every(Number.isInteger)||countB<1||countB>8||capability<0||capability>2)throw new RangeError("gate");
    switch(mode){
        case 0:if(special||value<0||value>=countB)throw new RangeError("mode0");break;
        case 1:if(special||capability!==2||value<0||value>255)throw new RangeError("mode1");break;
        case 2:
            if(capability===0)throw new RangeError("mode2 gate");
            if(special){if(value<0||value>8)throw new RangeError("special");value+=100;}
            else if(value<0||value>99)throw new RangeError("normalized index");break;
        default:throw new RangeError("mode");
    }
    return (word&0xe007)|(mode<<3)|(value<<5);
}
