import java.lang.classfile.*;
import java.lang.classfile.instruction.InvokeInstruction;
import java.lang.constant.*;
import java.nio.file.*;
import java.util.zip.*;

/** Puts a writeShortLE that netty 4.0 has too into a finished Grim jar: writeShort(Short.reverseBytes(value)).  java PatchShortLE.java in.jar out.jar */
public class PatchShortLE {
    public static void main(String[] a) throws Exception {
        int[] n = {0};
        try (ZipInputStream in = new ZipInputStream(Files.newInputStream(Path.of(a[0]))); ZipOutputStream out = new ZipOutputStream(Files.newOutputStream(Path.of(a[1])))) {
            for (ZipEntry e; (e = in.getNextEntry()) != null; ) {
                byte[] d = in.readAllBytes();
                if (e.getName().matches(".*/netty/buffer/ByteBufOperator\\w*Impl\\.class") && new String(d, "ISO-8859-1").contains("writeShortLE")) {
                    ClassFile cf = ClassFile.of();
                    d = cf.transformClass(cf.parse(d), ClassTransform.transformingMethodBodies(m -> m.methodName().equalsString("writeShortLE"), (b, x) -> {
                        if (x instanceof InvokeInstruction i && i.name().equalsString("writeShortLE")) {
                            b.i2s().invokestatic(ClassDesc.of("java.lang.Short"), "reverseBytes", MethodTypeDesc.of(ConstantDescs.CD_short, ConstantDescs.CD_short))
                             .invokevirtual(i.owner().asSymbol(), "writeShort", i.typeSymbol()); n[0]++;
                        } else b.with(x);
                    }));
                    System.out.println("patched " + e.getName());
                }
                out.putNextEntry(new ZipEntry(e.getName())); out.write(d); out.closeEntry();
            }
        }
        if (n[0] < 1) throw new IllegalStateException("nothing patched");
    }
}
