/*
 * F41c: le voci dei ripieghi (incluso da f41c.c). Elenco da metal-mancanti.py (prova-metal-analisi sul ramo prova/f41c,
 * run 52812856613: cache x86_64 della copia Anathema 0.1.5 contro il driver KBL di Tahoe 25G342). Sono i selettori dei
 * protocolli Metal di macOS 27 che nessuno implementa (driver, classi madri di macOS 27, adattatore) e che QuartzCore,
 * CoreDisplay, SkyLight, CoreImage o Metal usano davvero; in testa quelli di QuartzCore.
 */
static const struct f41c_voce F41C_VOCI[] = {
	/* texture lineari: nessun ripiego. In macOS 27 -[_MTLDevice minimumLinearTextureAlignmentForPixelFormat:] (e
	   requiredLinearTextureBytesPerRowForDescriptor:, minLinearTexturePitchAlignmentForDescriptor:mustMatchExactly:)
	   chiedono al driver il suo minLinearTextureAlignmentForPixelFormat: (run 52819771312): Metal dichiara lo stesso
	   allineamento che il driver controlla. f41c_allineamento resta in f41c-propri.c, non usato (solo il registro). */
	/* domande di capacità di QuartzCore a cui risponde _MTLDevice di macOS 27: si scrive la risposta e, con
	   HMLMetalAdattatoreF41cNo=..., si può dare NO (formati a 10 bit e XR, per lo schermo a 30 bit del NUC8) */
	{"MTLIGAccelDevice", "supportsExtendedXR10Formats", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsYCBCRFormats12", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsYCBCRPackedFormats12", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsLossyCompression", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsBufferlessClientStorageTexture", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsMemorylessRenderTargets", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsTileShaders", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	{"MTLIGAccelDevice", "supportsRasterOrderGroups", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 1},
	/* il driver risponde da sé, sempre 1 (lettura del framebuffer negli shader): sostituito, la risposta resta quella
	   del driver salvo HMLMetalAdattatoreF41cNo=isFramebufferReadSupported */
	{"MTLIGAccelDevice", "isFramebufferReadSupported", "c16@0:8", F41C_PROPRIO, 0, 0, (IMP)f41c_domanda, 2},
	/* QuartzCore (1 uso ciascuno) */
	{"MTLIGAccelDevice", "newTextureWithBytesNoCopy:length:descriptor:deallocator:", "@48@0:8^v16Q24@32@?40", F41C_PROPRIO, 0, 4,
	 (IMP)f41c_texture_da_byte, 0},
	{"MTLIGAccelRenderCommandEncoder", "dispatchThreadsPerTile:inRegion:", "v72@0:8{?=QQQ}16{?={?=QQQ}{?=QQQ}}40", F41C_ZERO, 0, 2, 0, 0},
	/* maxTotalThreadsPerThreadgroup di _MTLRenderPipelineState (0 in macOS 27) NON serve: i 6 usi di QuartzCore
	   (QuartzCore+0x297f92) sono su una pipeline di calcolo, dopo setComputePipelineState:, e MTLIGComputePipelineState
	   lo ha. f41c_fili resta in f41c-propri.c, non usato. */
	/* solo Metal: le «progress bins» di MTL4 sull'encoder di calcolo (nessun effetto: il driver non le conosce) */
	{"MTLIGAccelComputeCommandEncoder", "setSubstream:", "v24@0:8Q16", F41C_ZERO, 0, 1, 0, 0},
	{"MTLIGAccelComputeCommandEncoder", "waitForProgress:", "v24@0:8Q16", F41C_ZERO, 0, 1, 0, 0},
	{"MTLIGAccelComputeCommandEncoder", "waitForVirtualSubstream:", "v24@0:8Q16", F41C_ZERO, 0, 1, 0, 0},
	{"MTLIGAccelComputeCommandEncoder", "signalProgress:", "v24@0:8Q16", F41C_ZERO, 0, 1, 0, 0},
	{"MTLIGAccelComputeCommandEncoder", "beginVirtualSubstream", "Q16@0:8", F41C_ZERO, 0, 0, 0, 0},
	{"MTLIGAccelComputeCommandEncoder", "endVirtualSubstream", "v16@0:8", F41C_ZERO, 0, 0, 0, 0},
	{"MTLIGAccelComputeCommandEncoder", "nextVirtualSubstream", "Q16@0:8", F41C_ZERO, 0, 0, 0, 0},
	/* solo Metal: obbligatori nei protocolli di macOS 27 */
	{"MTLIGComputePipelineState", "forwardProgressUsage", "q16@0:8", F41C_ZERO, 0, 0, 0, 0},
	{"MTLIGAccelParallelRenderCommandEncoder", "barrierAfterQueueStages:beforeStages:", "v32@0:8Q16Q24", F41C_ZERO, 0, 2, 0, 0},
	{"MTLIGAccelTexture", "sparseSurfaceDefaultValue", "Q16@0:8", F41C_ZERO, 0, 0, 0, 0},
	{"MTLIGAccelTexture", "writeAccessPattern", "q16@0:8", F41C_ZERO, 0, 0, 0, 0},
	/* solo Metal: buffer figli (MTLBufferSPI) */
	{"MTLIGAccelBuffer", "parentGPUAddress", "Q16@0:8", F41C_INOLTRA, "gpuAddress", 0, 0, 0},   /* senza padre: sé stesso */
	{"MTLIGAccelBuffer", "parentGPUSize", "Q16@0:8", F41C_INOLTRA, "length", 0, 0, 0},
	{"MTLIGAccelBuffer", "setParentGPUAddress:", "v24@0:8Q16", F41C_ZERO, 0, 1, 0, 0},
	{"MTLIGAccelBuffer", "setParentGPUSize:", "v24@0:8Q16", F41C_ZERO, 0, 1, 0, 0},
};
