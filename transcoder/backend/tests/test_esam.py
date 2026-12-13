"""ESAM XML pasted as an escaped string."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ---------------------------------------------------------------------------------- ESAM ---
BREAKS = [602.90, 1152.79, 1617.12, 2100.10, 2570.37]


def _clean_scc():
    parts = ['<?xml version=\'1.0\' encoding=\'utf8\'?>',
             '<SignalProcessingNotification xmlns="urn:cablelabs:iptvservices:esam:xsd:signal:1" '
             'xmlns:sig="urn:cablelabs:md:xsd:signaling:3.0" '
             'xmlns:common="urn:cablelabs:iptvservices:esam:xsd:common:1" '
             'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" acquisitionPointIdentity="ExampleESAM">',
             '  <common:BatchInfo batchId="1">', '    <common:Source xsi:type="content:MovieType" />',
             '  </common:BatchInfo>']
    for n, t in enumerate(BREAKS):
        out, back = 2 * n + 1, 2 * n + 2
        parts += [
            '<!--CUE-OUT-->',
            f'<ResponseSignal acquisitionPointIdentity="ExampleESAM" acquisitionSignalID="{out}" '
            f'signalPointID="{t:.2f}" action="create">',
            f'    <sig:NPTPoint nptPoint="{t:.2f}" />',
            '  <sig:SCTE35PointDescriptor spliceCommandType="06">',
            f'      <sig:SegmentationDescriptorInfo segmentEventId="{n + 1}" segmentTypeId="52" '
            f'upidType="09" upid="{out}" duration="PT0S" segmentNumber="{n + 1}" segmentsExpected="01" />',
            '    </sig:SCTE35PointDescriptor>', '  </ResponseSignal>',
            f'<ConditioningInfo acquisitionSignalIDRef="{out}" startOffset="PT{int(t)}S" duration="PT0S" />',
            '<!--CUE-IN-->',
            f'<ResponseSignal acquisitionPointIdentity="ExampleESAM" acquisitionSignalID="{back}" '
            f'signalPointID="{t:.2f}" action="create">',
            f'    <sig:NPTPoint nptPoint="{t:.2f}" />',
            '  <sig:SCTE35PointDescriptor spliceCommandType="06">',
            f'      <sig:SegmentationDescriptorInfo segmentEventId="{n + 1}" segmentTypeId="53" '
            f'upidType="09" upid="{back}" />',
            '    </sig:SCTE35PointDescriptor>', '  </ResponseSignal>']
    parts.append('</SignalProcessingNotification>')
    return "\n".join(parts) + "\n"


def _escaped(xml):
    """The XML as it was pasted in the report: newlines as \\n and quotes as \\"."""
    return xml.replace("\n", "\\n").replace('"', '\\"')


def test_escaped_scc_as_pasted_is_read():
    from esam_processor import parse_esam_scc_xml, prepare_esam_events, scc_problem
    raw = _escaped(_clean_scc())
    assert '\\"' in raw and "\\n" in raw
    events = parse_esam_scc_xml(raw)
    assert len(events) == 10
    assert scc_problem(raw) == ""
    unique = prepare_esam_events(events, [(0.0, 3000.0)], 25)
    assert [round(e["npt"], 2) for e in unique] == BREAKS        # CUE-INs at the same NPT dropped
    assert all(e["segmentTypeId"] == "52" and e["duration"] == 0.0 for e in unique)
    # Wrapped in quotes too (copied from JSON).
    assert len(parse_esam_scc_xml('"' + raw + '"')) == 10


def test_clean_scc_and_mcc_any_namespace():
    from esam_processor import normalize_xml_input, parse_esam_scc_xml, parse_mcc_xml_asset_tags
    clean = _clean_scc()
    assert normalize_xml_input(clean) == clean.strip()
    assert len(parse_esam_scc_xml(clean)) == 10
    mcc = ('<ManifestConfirmConditionNotification xmlns="urn:example:other">'
           '<ManifestResponse acquisitionSignalID="1"><SegmentModify><Tag value="#EXT-X-ASSET:CAID=0x01"/>'
           '</SegmentModify></ManifestResponse></ManifestConfirmConditionNotification>')
    assert parse_mcc_xml_asset_tags(_escaped(mcc)) == {"1": "#EXT-X-ASSET:CAID=0x01"}


def test_unusable_scc_is_explained():
    from esam_processor import mcc_problem, scc_problem
    assert "cannot be read" in scc_problem("<SignalProcessingNotification")
    assert "no ResponseSignal" in scc_problem("<SignalProcessingNotification/>")
    assert mcc_problem("") == "" and "cannot be read" in mcc_problem("<x")


def test_markers_land_on_cue_boundaries(tmp_path):
    from esam_processor import process_esam_on_output, parse_esam_scc_xml, prepare_esam_events
    lines = ["#EXTM3U\n", "#EXT-X-TARGETDURATION:6\n"]
    t, starts = 0.0, []
    while t < 2600:
        nxt = min([b for b in BREAKS if b > t + 0.01] + [t + 6.0])
        starts.append(t)
        lines += [f"#EXTINF:{nxt - t:.6f},\n", f"seg{len(starts)}.ts\n"]
        t = nxt
    lines.append("#EXT-X-ENDLIST\n")
    (tmp_path / "variant_720p.m3u8").write_text("".join(lines))
    (tmp_path / "master.m3u8").write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nvariant_720p.m3u8\n")
    events = prepare_esam_events(parse_esam_scc_xml(_escaped(_clean_scc())), [(0.0, 3000.0)], 25)
    process_esam_on_output(str(tmp_path), events)
    out = (tmp_path / "variant_720p.m3u8").read_text().splitlines()
    assert out.count("#EXT-X-CUE-OUT:0") == 5 and out.count("#EXT-X-CUE-IN") == 5
    for b in BREAKS:                       # each pair sits right before the segment starting at b
        k = min(range(len(starts)), key=lambda i: abs(starts[i] - b))
        seg = out.index(f"seg{k + 1}.ts")
        assert out[seg - 3:seg - 1] == ["#EXT-X-CUE-OUT:0", "#EXT-X-CUE-IN"]
