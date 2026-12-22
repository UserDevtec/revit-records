//@category Revit
import ghidra.app.script.GhidraScript;
import ghidra.program.model.data.*;
import java.util.zip.GZIPInputStream;
import java.io.*;
import java.nio.*;
public class RfaLayout extends GhidraScript {
    StructureDataType struct(String name,String spec) {
        StructureDataType s=new StructureDataType(name,0);
        for(String field:spec.split(" ")) {
            int n=field.charAt(0)-'0';
            DataType type=n==2?WordDataType.dataType:n==4?DWordDataType.dataType:QWordDataType.dataType;
            s.add(type,n,field.substring(1),null);
        }
        return s;
    }
    public void run() throws Exception {
        byte[] bytes=new byte[(int)currentProgram.getMemory().getSize()];
        currentProgram.getMemory().getBytes(toAddr(0),bytes);
        ByteBuffer b=ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        int n=b.getInt(514);
        createLabel(toAddr(0),"CFB_header",true);
        createLabel(toAddr(512),"Global_ElemTable",true);
        createData(toAddr(512),struct("TableHeader","2tag 4count"));
        StructureDataType row=struct("ElementRow","8id 4a 4b 4c 8id2 8ref 4flags");
        createData(toAddr(518),new ArrayDataType(row,n,40));
        StructureDataType hdr=struct("PartitionBlock","2tag 4flags 4starts 4length 4payloadBytes 8kind");
        int count=0;
        try(PrintWriter out=new PrintWriter(getScriptArgs()[0])){
            out.println("rows="+n);
            for(int i=518+40*n+24;i+36<=bytes.length;i++){
                if(b.getShort(i)!=0xf28 || b.getShort(i+26)!=(short)0x8b1f) continue;
                int len=b.getInt(i+10);
                long t=b.getLong(i+18);
                int tail=i+18+len;
                if(b.getShort(tail)!=0xf21 || b.getInt(tail+2)!=len) throw new IOException("footer "+i);
                long size;
                try(GZIPInputStream in=new GZIPInputStream(new ByteArrayInputStream(bytes,i+26,len-8))){
                    size=in.transferTo(OutputStream.nullOutputStream());
                }
                createData(toAddr(i),hdr);
                createLabel(toAddr(i),"Block_"+count+"_kind_"+t,true);
                setPlateComment(toAddr(i),"GZIP CRC OK, decoded bytes "+size);
                out.println(i+" "+t+" "+size);
                count++;
                i=tail+5;
            }
            out.println("blocks="+count);
        }
    }
}
