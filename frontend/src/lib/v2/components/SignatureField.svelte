<script lang="ts">
  /**
   * Sign by drawing or by typed name, for the public estimate page. Typing is
   * there for a keyboard or a screen reader, so it is never the lesser choice.
   */
  import {
    SIGNATURE_HEIGHT,
    SIGNATURE_WIDTH,
    boxPoint,
    drawnStrokes,
    extend,
    strokesPath,
    type Strokes
  } from '#lib/v2/signature.js';

  let { name, ready = $bindable(false) }: { name: string; ready?: boolean } = $props();

  let kind = $state<'drawn' | 'typed'>('drawn');
  let strokes = $state.raw<Strokes>([]);
  let drawing = $state(false);

  let kept = $derived(drawnStrokes(strokes));
  let value = $derived(JSON.stringify(kind === 'typed' ? { kind } : { kind, strokes: kept }));

  $effect(() => {
    ready = kind === 'typed' ? name.trim() !== '' : kept.length > 0;
  });

  type PadEvent = PointerEvent & { currentTarget: SVGSVGElement };

  function start(e: PadEvent) {
    if (!e.isPrimary || e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drawing = true;
    strokes = [...strokes, boxPoint(e, e.currentTarget.getBoundingClientRect())];
  }
  function move(e: PadEvent) {
    if (!drawing || !e.isPrimary) return;
    strokes = extend(strokes, boxPoint(e, e.currentTarget.getBoundingClientRect()));
  }
  const stop = () => (drawing = false);
</script>

<fieldset class="sign">
  <legend>Your signature</legend>
  <div class="kinds">
    <label><input type="radio" bind:group={kind} value="drawn" />Draw it</label>
    <label><input type="radio" bind:group={kind} value="typed" />Use my typed name</label>
  </div>

  {#if kind === 'drawn'}
    <svg
      class="pad"
      role="img"
      aria-label="Draw your signature here, or choose to use your typed name"
      viewBox="0 0 {SIGNATURE_WIDTH} {SIGNATURE_HEIGHT}"
      onpointerdown={start}
      onpointermove={move}
      onpointerup={stop}
      onpointercancel={stop}
    >
      <line x1="40" y1="190" x2="560" y2="190" class="rule" />
      <path d={strokesPath(strokes)} class="ink" />
    </svg>
    <div class="under">
      <span>Sign with your finger or mouse</span>
      <button
        class="v2-btn v2-btn-sm"
        type="button"
        disabled={!strokes.length}
        onclick={() => (strokes = [])}
      >
        Clear
      </button>
    </div>
  {:else}
    <div class="typed" class:empty={!name.trim()}>
      {name.trim() || 'Enter your name above'}
    </div>
  {/if}
  <input type="hidden" name="signature" {value} />
</fieldset>

<style>
  .sign {
    margin: 14px 0 0;
    padding: 0;
    border: 0;
    max-width: 420px;
    min-width: 0;
  }
  legend {
    padding: 0;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--v2-slate);
  }
  .kinds {
    display: flex;
    flex-wrap: wrap;
    gap: 0 18px;
  }
  .kinds label {
    display: flex;
    align-items: center;
    gap: 7px;
    min-height: 44px;
    font-size: 13px;
  }
  .pad,
  .typed {
    display: block;
    width: 100%;
    aspect-ratio: 5 / 2;
    border: 1px solid var(--v2-line);
    border-radius: 6px;
    background: var(--v2-card);
  }
  .pad {
    touch-action: none;
    cursor: crosshair;
  }
  .rule {
    stroke: var(--v2-line);
    stroke-width: 2;
  }
  .ink {
    fill: none;
    stroke: var(--v2-ink);
    stroke-width: 4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .typed {
    display: grid;
    place-items: center;
    padding: 0 16px;
    font-family: 'Segoe Script', 'Brush Script MT', cursive;
    font-size: 30px;
    text-align: center;
    overflow: hidden;
    overflow-wrap: anywhere;
  }
  .typed.empty {
    font-family: inherit;
    font-size: 13px;
    color: var(--v2-slate);
  }
  .under {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-top: 6px;
    font-size: 11.5px;
    color: var(--v2-slate);
  }
  .under .v2-btn {
    min-height: 44px;
  }
</style>
