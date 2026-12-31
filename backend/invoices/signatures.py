"""A client's signature on an estimate.

A drawing is kept as pen strokes, never as an uploaded image: whole numbers in
a fixed box, so the PDF can draw it without trusting what a public page sent.
"""

import base64

from rest_framework import serializers

WIDTH = 600
HEIGHT = 240
MAX_POINTS = 3000
# A tap by accident is not a signature.
MIN_SPAN = 20

DRAWN = "drawn"
TYPED = "typed"
KINDS = ((DRAWN, "Drawn"), (TYPED, "Typed name"))

SIGN_AGAIN = "That signature could not be read. Draw it again, or type it instead."


class SignatureSerializer(serializers.Serializer):
    """`strokes` is one flat `[x, y, x, y, ...]` list per pen stroke."""

    kind = serializers.ChoiceField(choices=KINDS)
    strokes = serializers.ListField(
        child=serializers.ListField(
            child=serializers.IntegerField(min_value=0, max_value=WIDTH),
            min_length=4,
            max_length=MAX_POINTS * 2,
        ),
        max_length=200,
        required=False,
    )

    def validate(self, attrs):
        if attrs["kind"] == TYPED:
            return {"kind": TYPED, "strokes": []}
        strokes = attrs.get("strokes") or []
        xs = [x for stroke in strokes for x in stroke[::2]]
        ys = [y for stroke in strokes for y in stroke[1::2]]
        if (
            not strokes
            or any(len(stroke) % 2 for stroke in strokes)
            or len(xs) > MAX_POINTS
            or max(ys) > HEIGHT
            or max(max(xs) - min(xs), max(ys) - min(ys)) < MIN_SPAN
        ):
            raise serializers.ValidationError(SIGN_AGAIN)
        return {"kind": DRAWN, "strokes": strokes}


def signature_image(strokes):
    """The drawing as a `data:` URI for the PDF, or "" when there is none."""
    if not strokes:
        return ""
    path = "".join(
        "M" + "L".join(f"{int(x)} {int(y)}" for x, y in zip(s[::2], s[1::2]))
        for s in strokes
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">'
        f'<path d="{path}" fill="none" stroke="#111827" stroke-width="4" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
