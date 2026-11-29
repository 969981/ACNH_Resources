namespace Acnh.ItemCodec;
public static class RemakeCodec
{
    public static (int SelectorA,int Mode,int Value,int Upper) Decode(ushort word)
        => (word&7,(word>>3)&3,(word>>5)&255,(word>>13)&7);
    public static ushort Encode(ushort word,int mode,int value,int countB,int capability,bool eligible=false,bool special=false)
    {
        if(!eligible || countB<1 || countB>8 || capability<0 || capability>2)throw new ArgumentException("instance gate");
        switch(mode){
            case 0: if(special || value<0 || value>=countB)throw new ArgumentException("mode0");break;
            case 1: if(special || capability!=2 || value<0 || value>255)throw new ArgumentException("mode1");break;
            case 2:
                if(capability==0)throw new ArgumentException("mode2 gate");
                if(special){if(value<0 || value>8)throw new ArgumentException("special");value+=100;}
                else if(value<0 || value>99)throw new ArgumentException("normalized index");
                break;
            default:throw new ArgumentException("mode");
        }
        return (ushort)((word&0xe007)|(mode<<3)|(value<<5));
    }
}
