export const GLOSSARY: Record<string, string> = {
  strehl: 'Strehl ratio: peak intensity of the aberrated PSF relative to a diffraction-limited PSF (Maréchal approximation). Closer to 1 is better.',
  r0: "Fried parameter r₀: a measure of atmospheric turbulence strength (metres). Larger r₀ means weaker turbulence.",
  tau0: 'Coherence time τ₀: the timescale over which the atmosphere changes significantly (milliseconds). Smaller τ₀ means faster-changing turbulence.',
  piston: 'Piston: a uniform phase offset across the aperture. It produces zero slope, so no Shack-Hartmann system can measure it; it is excluded from RMS WFE metrics.',
  fried: "Fried geometry: DM actuators placed at the corners of the subaperture grid so each actuator sits at the corner shared by four subapertures.",
  zernike: 'Zernike polynomials: an orthogonal basis over the circular pupil used to represent wavefront aberrations by mode.',
  slodar: 'SLODAR: SCIDAR-based detection and ranging of turbulence — estimates the Cn²(h) profile (turbulence strength vs altitude).',
  stroke: 'Actuator stroke: the surface displacement of a DM actuator, in micrometres (µm). Clipped actuators have hit the stroke limit.',
  coupling: 'Inter-actuator coupling: how much one actuator’s influence leaks into its neighbours (0.3 = 30% at one pitch distance).',
};

export function glossary(term: string): string {
  return GLOSSARY[term] ?? '';
}
