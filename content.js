/* ==========================================================================
   SITE CONTENT — this is the only file you need to edit.

   • Maps:    put the image in the /maps folder, then add an entry to `maps`.
   • Scripts: put the file in the /scripts folder, then add an entry to `scripts`.
   • Leave a link as "" to hide it.
   ========================================================================== */

window.SITE = {
  name: "Michael Burnett",
  role: "Senior Remote Sensing Analyst",
  tagline: "I transform LiDAR, UAV and satellite imagery, field data, and other geospatial datasets into actionable maps and tools that support forest management, natural resource operations, and utility corridor management.",

  about: [
    "I work at the intersection of remote sensing, GIS and data science — building workflows that take raw point clouds and imagery through to tree-level metrics, individual tree inventory models and clear, decision-ready maps.",
    "Most of my day-to-day work is in Python and R, with ArcGIS Pro, Global Mapper, SNAP, MATLAB, ENVI, and QGIS for cartography. This site collects a few maps and scripts I'm proud of."
  ],

  skills: ["LiDAR processing", "Individual tree detection/inventory", "Image classification", "Vegetation management",
           "Python", "R", "GDAL / GeoPandas / rasterio", "terra / sf / lidR", "ArcGIS Pro", "QGIS", "Machine learning", "JavaScript", "Google Earth Engine"],

  links: {
    //github:   "https://github.com/YOUR-USERNAME",   // <- change me
    linkedin: "https://linkedin.com/in/mike-burnett-3173452b",                                    // e.g. "https://www.linkedin.com/in/your-name"
    email:    "mike.burnett2@gmail.com"                                     // e.g. "you@example.com"
  },

  /* ---------------------------------------------------------------- MAPS --
     image:  path to the image (jpg/png/webp, ~1600–2400 px wide works well)
     tags:   short labels shown under the title
     The three sample maps below are placeholders — replace them with your own. */
  maps: [
    {
      title: "Canopy Height Model",
      image: "maps/LSJ_2020BAP.avif",
      description: "Best Available Pixel (BAP) composite using Landsat and Sentinel scenes to develop cloud-free, surface reflectance pixel-based image composite capable of large-area production.When incorporated in a time series, they generate land cover, land cover change, and forest structural attributes information products in a dynamic, transparent, systematic, repeatable, and spatially exhaustive manner. This figure displays the 2020 BAP composite within the Lac St. Jean Silva21 hub site in Quebec. The acquisition of all pixels for this BAP composite were within 30 days of the first of August, 2020. The script used to generate this composite was adapted from a Landsat-only workflow using JavaScript in Google Earth Engine.",
      tags: ["Landsat", "Sentinel", "Google Earth Engine", "JavaScript"],
      year: "2021"
    },
    {
      title: "Milton, ON Land Cover Map",
      image: "maps/Milton_LandCoverMap.jpg",
      description: "The distribution of land covers surrounding Urban Milton in the 2011 land cover product.",
      tags: ["Land Cover", "Classification", "Remote Sensing", "ArcGIS"],
      year: "2021"
    },
    {
      title: "American Association of Geographers 2021 Poster",
      image: "maps/AAG_Poster.jpg",
      description: "Individual tree crowns classified to species group along a distribution line corridor.",
      tags: ["Conference", "R", "Manuscript"],
      year: "2021"
    },
    {
      title: "Linear Regression of Annual Mean Nightlights in Metro Vancouver 1992-2013",
      image: "maps/Vancouver_NightlightsLinReg.jpg",
      description: "Linear regression analysis of annual mean nightlight intensity in Metro Vancouver from 1992 to 2013.",
      tags: ["Remote Sensing", "Linear Regression", "Time Series", "R"],
      year: "2022"
    }

  ],

  /* ------------------------------------------------------------- SCRIPTS --
     language: "python" or "r" (controls the badge, filter and highlighting) */
  scripts: [
    {
      title: "Segmentation Scoring Model Builder and Deployer",
      file: "scripts/segmentation_score.py",
      language: "python",
      description: "Reads LAZ data and shapefiles, clips and produces voxel features using gap fractions, and tests several classifiers with the data before selecting the optimal model for deployment.",
      tags: ["LASTools", "AWS / boto3", "regex", "LiDAR"]
    },
    {
      title: "Second LAZ point cloud cleaning step",
      file: "scripts/process_tiles.py",
      language: "python",
      description: "Applied as a secondary stage to the LiDAR point cloud cleaning process where above ground and below ground noise is removed.",
      tags: ["LASTools", "AWS / boto3", "regex", "LiDAR"]
    },
    {
      title: "Generate Pinning Plots",
      file: "scripts/generatePinningPlots.R",
      language: "r",
      description: "Generates stratified plots from various spatial datasets (vector or raster).",
      tags: ["terra", "sf", "sgsR"]
    },
    {
      title: "Visualize Stage 1 QC",
      file: "scripts/visualize_stage1QC.R",
      language: "r",
      description: "Visualizes Stage 1 quality control results for point cloud data, providing an overview of classification and coverage of forest segmentation.",
      tags: ["lidR", "sf", "leaflet"]
    },
    {
      title: "Stage 1 QC Batch Processing",
      file: "scripts/stage1_QC_batch.py",
      language: "python",
      description: "Performs batch processing for segmentation quality control of 3D shapefiles data, automating the assessment of classification and coverage using CHM tiff data maniputation.",
      tags: ["Geopandas", "rasterio", "Matplotlib", "pandas"]
    },
    {
      title: "Change Z geometry from height in shapefiles",
      file: "scripts/changeZgeometry_fromHeight.R",
      language: "r",
      description: "Modifies the Z geometry of segmentation in a shapefile based on the Height attribute, useful for 3D spatial data adjustments.",
      tags: ["sf", "CRS", "3D spatial data"]
    },
    {
      title: "Delete Disabled AWS Compute Environments",
      file: "scripts/AWS_DeleteDisabledComputeEnvironments.py",
      language: "python",
      description: "Deletes AWS compute environments that are disabled, helping to manage cloud resources efficiently.",
      tags: ["boto3", "AWS", "Cloud Resource Management"]
    },
    {
      title: "View All LAZ Files",
      file: "scripts/viewAllLAZ.R",
      language: "r",
      description: "Visualizes all LAZ files in a directory, immediately opening the following file for rapid inspection, aiding in point cloud data management.",
      tags: ["lidR", "rgl", "R-visualization"]
    }
  ]
};
