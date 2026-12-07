import java.util.Arrays;

/** Массив логических значений Funny. */
public final class ImmutableBoolArray {
    private final boolean[] data;

    private ImmutableBoolArray(boolean[] data) {
        this.data = data;
    }

    public static ImmutableBoolArray of(boolean... elems) {
        return copyOf(elems);
    }

    public static ImmutableBoolArray copyOf(boolean[] source) {
        return new ImmutableBoolArray(source.clone());
    }

    public int length() {
        return data.length;
    }

    public boolean get(int index) {
        return data[index];
    }

    public ImmutableBoolArray with(int index, boolean value) {
        if (index < 0) {
            throw new ArrayIndexOutOfBoundsException(index);
        }
        if (index == Integer.MAX_VALUE) {
            throw new OutOfMemoryError("Required array length exceeds the JVM limit");
        }
        boolean[] updated = Arrays.copyOf(data, Math.max(data.length, index + 1));
        updated[index] = value;
        return new ImmutableBoolArray(updated);
    }
}
