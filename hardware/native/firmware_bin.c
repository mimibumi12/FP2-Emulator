#include <stddef.h>
#include <stdint.h>

// FP2 1.01 container byte layout. Use the vendor's per-region initialization
// from the public file header. The caller checks the stock SHA-256 before use.
void fp2_read_region(const uint8_t *header, uint8_t *data, size_t size)
{
    uint32_t state = (uint32_t)header[12] | (uint32_t)header[13] << 8 |
                     (uint32_t)header[14] << 16 | (uint32_t)header[15] << 24;
    for (size_t i = 0; i < size; i++) {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 15;
        data[i] = (uint8_t)(data[i] - state);
    }
}
