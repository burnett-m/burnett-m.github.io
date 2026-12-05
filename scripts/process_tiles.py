import os
import re
import shutil
import subprocess
import sys
import argparse
import boto3
from tempfile import TemporaryDirectory


def noiseRemoval_tile(poly, bucket, InputDir, OutLocal, OutDir, belowGroundThresh, binWidth, gapBins, s3Client):
    """
    Downloads {poly}.laz from s3://{bucket}/{InputDir}, runs the LAStools
    below-ground + high-outlier noise removal pipeline on it locally (into
    OutLocal), and uploads the results back to s3://{bucket}/{OutDir}:
        {OutDir}cleanedLAZ/{poly}.laz    -- noise removed
        {OutDir}RemovedLAZ/{poly}.laz    -- noise only (QA)
    or, if no qualifying high-outlier gap was found in the Z histogram:
        {OutDir}failedPolys/{poly}.txt

    LAStools works on local files only (no s3:// / vsis3 support like GDAL
    has for rasterio/geopandas), so each tile is downloaded and its outputs
    uploaded explicitly, rather than opened directly from S3.
    """
    print(f"Processing {poly}")
    LASTOOLS_DIR = "/lastools"

    fname = f"{poly}.laz"
    input_laz = os.path.join(OutLocal, fname)
    s3Client.download_file(bucket, os.path.join(InputDir, fname), input_laz)

    subground_noise_laz_classified = os.path.join(OutLocal, "subgroundNoiseClassified.laz")
    subground_class_histo         = os.path.join(OutLocal, "classHisto.txt")
    subground_noise_laz            = os.path.join(OutLocal, "subgroundNoise.laz")
    subground_cleaned_laz          = os.path.join(OutLocal, "subgroundCleaned.laz")
    terrain_reclassified            = os.path.join(OutLocal, "terrain_class.laz")
    normalized_laz                  = os.path.join(OutLocal, "norm.laz")
    histo_file                      = os.path.join(OutLocal, "histo.txt")
    final_classified_laz            = os.path.join(OutLocal, "finalClassified.laz")
    removedCloud_laz                = os.path.join(OutLocal, "aboveGroundNoise.laz")
    cleaned_laz                     = os.path.join(OutLocal, f"cleaned_{fname}")
    removed_laz                     = os.path.join(OutLocal, f"removed_{fname}")
    failed_marker                   = os.path.join(OutLocal, f"{poly}.txt")

    # 1. Classify below-ground points as noise (class 7), split off.
    subprocess.run(["/LAStools/bin/lasheight64", "-i", input_laz, "-o", subground_noise_laz_classified,
                     "-classify_below", str(belowGroundThresh), "7"], check=True)
    subprocess.run(["/LAStools/bin/lasinfo64", "-i", subground_noise_laz_classified, "-histo", "classification", "1",
                     "-o", subground_class_histo], check=True)
    print("Removing below-ground noise. LAZ classes:")
    has_subground_noise = parse_class_histo(subground_class_histo, 7)

    if has_subground_noise == True:
        subprocess.run(["/LAStools/bin/las2las64", "-i", subground_noise_laz_classified, "-keep_class", "7",
                         "-o", subground_noise_laz], check=True)
    subprocess.run(["/LAStools/bin/las2las64", "-i", subground_noise_laz_classified, "-drop_class", "7",
                     "-o", subground_cleaned_laz], check=True)

    # 2. Re-run ground classification on the below-ground-noise-cleaned tile.
    subprocess.run(["/LAStools/bin/lasground64", "-i", subground_cleaned_laz, "-wilderness",
                     "-o", terrain_reclassified], check=True)

    # 3. Normalize (height above ground) for gap-finding only.
    subprocess.run(["/LAStools/bin/lasheight64", "-i", terrain_reclassified, "-o", normalized_laz,
                     "-replace_z"], check=True)
    subprocess.run(["/LAStools/bin/lasinfo64", "-i", normalized_laz, "-histo", "z", str(binWidth),
                     "-o", histo_file], check=True)

    cutoff = find_gap_cutoff(histo_file, binWidth, gapBins)
    if cutoff is None:
        print(f"No gap of {gapBins}+ empty bins found for {poly}")
        with open(failed_marker, "w") as f:
            f.write(f"{poly}: no gap of {gapBins}+ empty bins found\n")
        s3Client.upload_file(failed_marker, bucket, os.path.join(OutDir, "failedPolys", f"{poly}.txt"))
        shutil.copy(subground_cleaned_laz,cleaned_laz)
        has_above_noise = False

    else:
        print(f"Using cutoff: removing points more than {cutoff} m above ground")

        # 4. Classify high-outlier points as noise (class 7) on the
        #    ground-reclassified tile, into its own file.
        subprocess.run(["/LAStools/bin/lasheight64", "-i", terrain_reclassified, "-classify_above", str(cutoff), "7",
                        "-o", final_classified_laz], check=True)

        # 5. Split final_classified_laz into cleaned output + above-ground
        #    noise-only file. Guarded the same way the below-ground split is,
        #    in case nothing is above cutoff.
        subprocess.run(["/LAStools/bin/las2las64", "-i", final_classified_laz, "-drop_class", "7",
                        "-o", cleaned_laz], check=True)

        above_histo = os.path.join(OutLocal, "aboveHisto.txt")
        subprocess.run(["/LAStools/bin/lasinfo64", "-i", final_classified_laz, "-histo", "classification", "1",
                        "-o", above_histo], check=True)
        print("Removing above-ground noise. LAZ classes:")
        has_above_noise = parse_class_histo(above_histo, 7)
        if has_above_noise:
            subprocess.run(["/LAStools/bin/las2las64", "-i", final_classified_laz, "-keep_class", "7",
                            "-o", removedCloud_laz], check=True)

    # 6. Merge below-ground + above-ground noise into one Removed file.
    if has_subground_noise and has_above_noise:
        print(f"Merging removed clouds for {poly}")
        subprocess.run(["/LAStools/bin/lasmerge64", "-i", removedCloud_laz, subground_noise_laz,
                         "-o", removed_laz], check=True)
    elif has_above_noise:
        print(f"Only above-ground noise for {poly}")
        shutil.copy(removedCloud_laz, removed_laz)
    elif has_subground_noise:
        print(f"Only below-ground noise for {poly}")
        shutil.copy(subground_noise_laz, removed_laz)
    else:
        print(f"No noise points found for {poly}")
        removed_laz = None  # nothing removed at all -- nothing to upload

    s3Client.upload_file(cleaned_laz, bucket, os.path.join(OutDir, "cleanedLAZ", fname))
    if removed_laz:
        s3Client.upload_file(removed_laz, bucket, os.path.join(OutDir, "RemovedLAZ", fname))
    else:
        print(f"No noise points found for {poly} -- nothing to write to RemovedLAZ")

    print(f"Cleaned file written to: s3://{bucket}/{os.path.join(OutDir, 'cleanedLAZ', fname)}")


def parse_class_histo(histo_file, target_class):
    with open(histo_file) as f:
        counts = {
            int(float(m.group(1))): int(m.group(2))
            for line in f
            if (m := re.search(r"bin\s+(-?[0-9.]+)\s+has\s+([0-9]+)", line))
        }
    print(counts)
    if counts.get(target_class, 0) > 0:
        return True
    else:
        return False
    # return counts.get(target_class, 0) > 0


def find_gap_cutoff(histo_file, bin_width, gap_bins):
    # lasinfo omits empty bins entirely, so a gap shows up as a jump between
    # consecutive PRINTED bin values -- not as a printed zero count
    with open(histo_file) as f:
        lines = f.readlines()
    bin_pattern = re.compile(r"bin\s+(-?[0-9.]+)\s+has\s+([0-9]+)")
    bin_values = [float(m.group(1)) for line in lines if (m := bin_pattern.search(line))]

    if not bin_values:
        raise RuntimeError(
            f"No 'bin ... has ...' lines found in {histo_file} -- "
            "check that lasinfo actually wrote a histogram to this file."
        )

    gaps = []
    for i in range(len(bin_values) - 1):
        empty_between = round((bin_values[i + 1] - bin_values[i]) / bin_width) - 1
        if empty_between >= gap_bins:
            gaps.append((bin_values[i], bin_values[i + 1], empty_between))
            break  # first qualifying gap scanning bottom-up

    if not gaps or gaps[-1][0] < 0:
        return None

    for after_z, resumes_at_z, empty_count in gaps:
        print(f"  gap: after z={after_z} resumes at z={resumes_at_z} ({empty_count} empty bins)")

    return gaps[-1][0] + 2


def main():
    ############################

    # Checks for sufficient number of arguments and exits if untrue
    if len(sys.argv) < 9:
        print('Usage:  process_tiles.py s3Bucket inputDir outputDir belowGroundThresh binWidth gapBins filesToProcessList NumFilesToProcessPerContainer')
        exit(-1)

    # Adds and sets up arguments with help information to the process_tiles.py script
    ap = argparse.ArgumentParser()
    ap.add_argument('s3_bucket', help='Name of bucket that contains the input LAZ tiles and the filesToProcessList')
    ap.add_argument("InputDir", type=str, help="Prefix (folder) under the bucket containing the input LAZ tiles.")
    ap.add_argument("OutDir", type=str, help="Prefix (folder) under the bucket to write cleanedLAZ/RemovedLAZ/failedPolys under.")
    ap.add_argument("belowGroundThresh", type=float, help="Height (m) below the ground TIN a point must fall to be classed as noise (e.g. -0.5).")
    ap.add_argument("binWidth", type=float, help="Z-histogram bin width in metres, used to find the high-outlier gap (e.g. 1).")
    ap.add_argument("gapBins", type=int, help="Minimum run of consecutive empty histogram bins that counts as the high-outlier gap (e.g. 5).")
    ap.add_argument('filesToProcessList', help='filename of filesToProcessList on the S3')
    ap.add_argument('num_files_to_Process', help='number of files to process with this container instance', type=int)

    # parses the arguments and makes them available for use
    args = ap.parse_args()

    d = vars(args)
    for key in d:
        print(key, ":", d[key])

    # Set up the file index based on the array index and the number of files to process argument
    if "AWS_BATCH_JOB_ARRAY_INDEX" in os.environ:
        sys.stdout.write("AWS_BATCH_JOB_ARRAY_INDEX : " + os.environ.get('AWS_BATCH_JOB_ARRAY_INDEX') + "\n")
        sys.stdout.flush()
        fileIndexS = os.environ.get('AWS_BATCH_JOB_ARRAY_INDEX')
        fileIndex = int(fileIndexS) * args.num_files_to_Process
    else:
        fileIndex = 0

    # Store s3 bucket name in the input_bucket variable
    input_bucket = args.s3_bucket

    s3 = boto3.client('s3')

    # List files in directory
    response = s3.list_objects_v2(Bucket=input_bucket, Prefix=args.filesToProcessList.rsplit('/', 1)[0] + '/')
    if 'Contents' in response:
        print(f"Files in {args.InputDir}:")
        for obj in response['Contents']:
            print(obj['Key'])

    # Download the filesToProcessList
    if len(args.filesToProcessList) > 0:
        try:
            s3.download_file(input_bucket, args.filesToProcessList, os.path.basename(args.filesToProcessList))
        except Exception as e:
            print("Could not download filesToProcessList " + input_bucket + "/" + args.filesToProcessList + f" ({e})")
            exit(-1)
        else:
            print("Downloaded filesToProcessList " + input_bucket + "/" + args.filesToProcessList + "\n")

    if os.path.isfile(os.path.basename(args.filesToProcessList)):
        list_file = open(os.path.basename(args.filesToProcessList), 'r')
        standID_list = list_file.read().splitlines()

    outLocal = TemporaryDirectory()  # add delete=False argument for debug
    print(f"Using temp directory {outLocal.name} for output")

    for x in range(args.num_files_to_Process):
        if fileIndex + x < len(standID_list):
            poly_to_process = standID_list[fileIndex + x]
            poly_to_process = poly_to_process.replace(".laz", "").replace(".las", "")
            print(f"Processing {poly_to_process} from index {fileIndex + x}")
            noiseRemoval_tile(poly_to_process, args.s3_bucket, args.InputDir, outLocal.name, args.OutDir,
                               args.belowGroundThresh, args.binWidth, args.gapBins, s3)


if __name__ == "__main__":
    main()