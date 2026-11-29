"""Offline reference for the conditional 16-bit remake parameter.
No game writes; caller supplies already-resolved instance gates.
Normalized successful paths only, not the native partial-failure side effects.
"""
def decode(word):
    if type(word) is not int or not 0<=word<=65535:raise ValueError("word")
    return (word&7,(word>>3)&3,(word>>5)&255,(word>>13)&7)

def encode(word,mode,value,count_b,capability,*,eligible=False,special=False):
    decode(word)
    if eligible is not True or type(count_b) is not int or not 1<=count_b<=8:
        raise ValueError("instance gate")
    if any(type(x) is not int for x in (mode,value,capability)) or capability not in (0,1,2):
        raise ValueError("parameter")
    if mode==0:
        if special or not 0<=value<count_b:raise ValueError("mode0")
    elif mode==1:
        if special or capability!=2 or not 0<=value<=255:raise ValueError("mode1")
    elif mode==2:
        if capability not in (1,2):raise ValueError("mode2 gate")
        if special:
            if not 0<=value<=8:raise ValueError("special index")
            value+=100
        elif not 0<=value<=99:raise ValueError("normalized index")
    else:raise ValueError("mode")
    return (word&0xe007)|(mode<<3)|(value<<5)

def vectors():
    rows=[]
    def add(word,mode,value,count,cap,eligible=True,special=False):
        try:expected=encode(word,mode,value,count,cap,eligible=eligible,special=special)
        except ValueError:expected=None
        rows.append(dict(word=word,mode=mode,value=value,count=count,cap=cap,eligible=eligible,special=special,expected=expected))
    for word in (0,0xffff,0xa5a5):
        for count in range(1,9):
            for value in range(-1,10):add(word,0,value,count,0)
        for cap in range(3):
            for value in (-1,0,1,99,100,255,256):add(word,1,value,8,cap)
            for value in range(-1,101):add(word,2,value,8,cap)
            for value in range(-1,10):add(word,2,value,8,cap,special=True)
        add(word,0,0,0,0);add(word,0,0,8,0,False);add(word,3,0,8,2)
    return rows
if __name__=="__main__":
    import json,sys
    from pathlib import Path
    rows=vectors()
    for x in rows:
        if x["expected"] is not None:assert (x["expected"]&0xe007)==(x["word"]&0xe007)
    Path(sys.argv[1]).write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
    print("remake vectors",len(rows))
