import java.awt.*;
import java.awt.font.TextLayout;
import java.awt.geom.*;
import java.awt.image.BufferedImage;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import javax.imageio.ImageIO;

// Portrait proof at the ZC100's native resolution. Coordinates are CardExchange design units.
public final class Badge {
    static final int W=640,H=1006;
    static final Color BLACK=new Color(0x111111);
    static final Font BOLD=new Font("Liberation Sans",Font.BOLD,100);
    static final Font NORMAL=new Font("Liberation Sans",Font.PLAIN,100);

    static void label(Graphics2D g, String s, Font f, double cx, double cy,
                      double width, double height, Color ink, boolean uniform) {
        if(s.isBlank())return;
        if(f.canDisplayUpTo(s)!=-1)throw new IllegalArgumentException("Unsupported glyph");
        Shape shape=new TextLayout(s,f,g.getFontRenderContext()).getOutline(null);
        Rectangle2D b=shape.getBounds2D();
        double sx=width/b.getWidth(),sy=height/b.getHeight();
        if(uniform)sy=sx=Math.min(sx,sy);
        AffineTransform t=AffineTransform.getTranslateInstance(cx,cy);
        t.scale(sx,sy);
        t.translate(-b.getCenterX(),-b.getCenterY());
        g.setColor(ink);
        Shape outline=t.createTransformedShape(shape);
        g.fill(outline);
        if(!uniform){
            g.setStroke(new BasicStroke(0.55f));
            g.draw(outline);
        }
    }
    static void picture(Graphics2D g,Path p,double x,double y,double w,double h,boolean white)throws IOException{
        BufferedImage src=ImageIO.read(p.toFile());
        if(white) {
            for(int row=0;row<src.getHeight();row++)for(int col=0;col<src.getWidth();col++)
                src.setRGB(col,row,src.getRGB(col,row)|0xffffff);
        }
        AffineTransform t=AffineTransform.getTranslateInstance(x,y);
        t.scale(w/src.getWidth(),h/src.getHeight());
        g.drawImage(src,t,null);
    }
    static void employee(Graphics2D g,Path art,String title,String num)throws IOException{
        picture(g,art,0,0,204,324,false);
        // Use the template text boxes, including the number centered at 184.1 + 19/2.
        for(int i=0;i<2;i++){
            String line=i==0?title:num;
            if(line.isBlank())continue;
            Font font=(i==0?BOLD:NORMAL).deriveFont(i==0?30f:12.2f);
            if(font.canDisplayUpTo(line)!=-1)throw new IllegalArgumentException("Unsupported glyph");
            TextLayout text=new TextLayout(line,font,g.getFontRenderContext());
            double scale=Math.min(1,(i==0?190:194)/text.getAdvance());
            g.setColor(new Color(i==0?0x171723:0x85858b));
            Graphics2D lineG=(Graphics2D)g.create();
            lineG.translate(i==0?101.64:102,i==0?160.96:193.6);
            lineG.scale(scale,scale);
            text.draw(lineG,-text.getAdvance()/2,(text.getAscent()-text.getDescent())/2);
            lineG.dispose();
        }
    }
    static void temporary(Graphics2D g,Path assets,String kind,String number)throws Exception{
        boolean visitor=kind.equals("visitor");
        Color paper=new Color(visitor?0x015196:0xffd426);
        Color ink=visitor?Color.WHITE:Color.BLACK;
        g.setColor(paper);
        g.fillRect(0,0,204,324);
        picture(g,assets.resolve("logo.png"),15,48,174,38.54313,visitor);

        Font condensed=Font.createFont(Font.TRUETYPE_FONT,assets.resolve("Anton-Regular.ttf").toFile()).deriveFont(100f);
        label(g,visitor?"VISITOR":"CONTRACTOR",condensed,102,122,visitor?123:178,25,ink,false);
        g.setColor(ink);
        g.fill(new Rectangle2D.Double(7,145,190,1.35));
        Font digits=Font.createFont(Font.TRUETYPE_FONT,assets.resolve("number.ttf").toFile()).deriveFont(100f);
        label(g,number,digits,102,202.5,188,82,ink,true);
        picture(g,assets.resolve("accent.png"),0,252,204,36,visitor);
        g.setColor(visitor?Color.WHITE:BLACK);g.fillRect(0,290,204,34);
        label(g,"TEMPORARY ACCESS",BOLD,102,307,186,11,paper,true);
    }
    public static void main(String[] args)throws Exception{
        ImageIO.setUseCache(false);
        BufferedImage img=new BufferedImage(W,H,BufferedImage.TYPE_INT_RGB);
        Graphics2D g=img.createGraphics();
        g.scale(W/204d,H/324d);
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING,RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION,RenderingHints.VALUE_INTERPOLATION_BICUBIC);
        g.setRenderingHint(RenderingHints.KEY_FRACTIONALMETRICS,RenderingHints.VALUE_FRACTIONALMETRICS_ON);
        BufferedReader in=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
        String title=in.readLine(),number=in.readLine();
        if(args[0].equals("employee"))employee(g,Path.of(args[1]),title,number);
        else temporary(g,Path.of(args[1]),args[0],number);
        g.dispose();
        ImageIO.write(img,"png",System.out);
    }
}
