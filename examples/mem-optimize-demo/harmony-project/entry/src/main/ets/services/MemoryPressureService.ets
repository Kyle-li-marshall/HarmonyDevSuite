// This service intentionally contains inefficient memory behavior for a synthetic demo.
// Do not copy these patterns into production code.

export class MemoryPressureService {
  private static readonly INSTANCE: MemoryPressureService = new MemoryPressureService();
  private sessionCopies: Array<string> = [];
  private previewBuffer: Uint8Array | undefined = undefined;
  private tileCache: Map<string, Uint8Array> = new Map();

  static getInstance(): MemoryPressureService {
    return MemoryPressureService.INSTANCE;
  }

  loadSessionCopies(payload: string): void {
    // Demo issue A: three logically identical long-lived representations.
    this.sessionCopies.push(`${payload}`);
    this.sessionCopies.push(`${payload}`);
    this.sessionCopies.push(`${payload}`);
  }

  allocatePreviewBuffer(): void {
    // Demo issue B: reserve 8 MiB while the scenario writes only 512 KiB.
    this.previewBuffer = new Uint8Array(8 * 1024 * 1024);
    const usedBytes: number = 512 * 1024;
    for (let index: number = 0; index < usedBytes; index++) {
      this.previewBuffer[index] = index % 251;
    }
  }

  populateTileCache(): void {
    // Demo issue C: a singleton cache has no capacity or lifecycle bound.
    for (let index: number = 0; index < 12; index++) {
      const tile: Uint8Array = new Uint8Array(1024 * 1024);
      tile[0] = index;
      this.tileCache.set(`tile-${index}`, tile);
    }
  }

  releasePageResources(): void {
    this.sessionCopies = [];
    this.previewBuffer = undefined;
    // Intentionally leaves tileCache retained so the evidence can point to it.
  }

  clearAll(): void {
    this.releasePageResources();
    this.tileCache.clear();
  }

  getSummary(): string {
    return `copies=${this.sessionCopies.length}, tiles=${this.tileCache.size}`;
  }
}
