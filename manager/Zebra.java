import com.zebra.sdk.comm.TcpConnection;
import com.zebra.sdk.common.card.containers.GraphicsInfo;
import com.zebra.sdk.common.card.enumerations.*;
import com.zebra.sdk.common.card.graphics.ZebraCardGraphics;
import com.zebra.sdk.common.card.graphics.enumerations.PrinterModel;
import com.zebra.sdk.common.card.graphics.enumerations.RotationType;
import com.zebra.sdk.common.card.printer.ZebraCardPrinter;
import com.zebra.sdk.common.card.printer.ZebraCardPrinterFactory;
import java.awt.Color;
import java.awt.image.BufferedImage;
import java.io.*;
import java.util.ArrayList;
import javax.imageio.ImageIO;

public final class Zebra {
    static GraphicsInfo panel(BufferedImage bitmap,PrintType type)throws Exception{
        GraphicsInfo info=new GraphicsInfo();
        info.side=CardSide.Front;
        info.printType=type;
        info.fillColor=bitmap==null?1:-1;
        info.graphicType=bitmap==null?GraphicType.NA:GraphicType.BMP;
        if(bitmap!=null){
            ByteArrayOutputStream data=new ByteArrayOutputStream();
            ImageIO.write(bitmap,"png",data);
            ZebraCardGraphics graphics=new ZebraCardGraphics(null);
            try{
                graphics.setPrinterModel(PrinterModel.ZC100);
                graphics.initialize(1006,640,OrientationType.Landscape,type,Color.WHITE);
                graphics.drawImage(data.toByteArray(),0,0,1006,640,RotationType.RotateNoneFlipNone);
                info.graphicData=graphics.createImage();
            }finally{graphics.close();}
        }
        return info;
    }
    static ArrayList<GraphicsInfo> separate(BufferedImage proof)throws Exception{
        if(proof.getWidth()!=640 || proof.getHeight()!=1006)throw new IOException("Invalid size");
        BufferedImage color=new BufferedImage(1006,640,BufferedImage.TYPE_INT_RGB);
        BufferedImage black=new BufferedImage(1006,640,BufferedImage.TYPE_INT_RGB);
        for(int y=0;y<1006;y++)for(int x=0;x<640;x++){
            int rgb=proof.getRGB(x,y)&0xffffff;
            // Reserve the resin panel for black artwork and employee lettering.
            boolean k=rgb==0x171723 || rgb==0x22212b ||
                ((rgb>>16)<30 && ((rgb>>8)&255)<30 && (rgb&255)<30);
            color.setRGB(1005-y,x,k?0xffffff:rgb);
            black.setRGB(1005-y,x,k?0:0xffffff);
        }
        ArrayList<GraphicsInfo> panels=new ArrayList<>();
        panels.add(panel(color,PrintType.Color));
        panels.add(panel(black,PrintType.MonoK));
        panels.add(panel(null,PrintType.Overlay));
        return panels;
    }
    public static void main(String[] args)throws Exception{
        ImageIO.setUseCache(false);
        var panels=separate(ImageIO.read(System.in));
        if(args.length==0){
            for(var p:panels)if(p.graphicData!=null){
                byte[] data=p.graphicData.getImageData();
                System.out.println(p.printType+" "+data.length);
            }
            return;
        }
        var link=new TcpConnection(args[0],9100,6000,1000);
        ZebraCardPrinter device=null;
        try{
            link.open();
            device=ZebraCardPrinterFactory.getInstance(link);
            if(device==null || !device.getPrinterInformation().model.toUpperCase().replace(" ","").contains("ZC100")){
                System.out.println("WRONG_MODEL");
                return;
            }
            System.out.println("SENDING");
            int id=device.print(1,panels);
            System.out.println("ACCEPTED "+id);
            for(int i=0;i<480;i++){
                Thread.sleep(1500);
                var status=device.getJobStatus(id);
                if("done_ok".equals(status.printStatus)){System.out.println("PRINTED");return;}
                var state=device.getPrinterStatus();
                var alarm=state.errorInfo;
                if(alarm==null || alarm.value==0)alarm=state.alarmInfo;
                if((alarm==null || alarm.value==0) && status.errorInfo!=null)alarm=status.errorInfo;
                if(alarm!=null && alarm.value!=0){
                    String detail=String.valueOf(alarm.description).replaceAll("[\\r\\n]+"," ");
                    System.out.println("ALARM "+alarm.value+" "+detail);
                }else{
                    System.out.println("STATE "+state.status+" / "+status.printStatus);
                }
                if("done_error".equals(status.printStatus)||status.printStatus.contains("cancel")){
                    System.out.println("STOPPED");return;
                }
            }
        } finally {
            try{if(device!=null)device.destroy();}finally{link.close();}
        }
    }
}
