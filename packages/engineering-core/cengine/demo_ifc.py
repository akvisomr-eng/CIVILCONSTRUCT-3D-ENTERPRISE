"""Berkas IFC4 contoh yang SAH — dihasilkan IfcOpenShell 0.9.0.post1.

Disimpan sebagai teks Python (bukan aset biner) karena fungsi serverless Vercel
hanya membundel berkas ``.py`` di ``api/_lib/**``; aset lain tidak ikut sehingga
endpoint demo akan gagal di produksi meski lulus di lokal.

Isi berkas (bukan dikarang tangan):

* satuan panjang milimeter (``IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.)``);
* 2 lantai: Lantai 1 (elevasi 0), Lantai 2 (elevasi 3,2 m);
* 2 dinding 6 m x 3 m x 0,2 m dan 4 m x 3 m x 0,2 m di Lantai 1;
* 1 pelat lantai 8 m x 6 m x 0,2 m di Lantai 2.

Untuk memeriksa ulang dengan pihak ketiga::

    import ifcopenshell
    ifcopenshell.open(path)

Jangan mengubah teks di bawah dengan tangan — hasilkan ulang lewat IfcOpenShell
agar tetap sah menurut implementasi IFC di luar proyek ini.
"""

DEMO_IFC = """\
ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition[DesignTransferView]'),'2;1');
FILE_NAME('/dev/null','2026-12-12T13:44:06+00:00',(''),(''),'IfcOpenShell 0.9.0.post1','IfcOpenShell 0.9.0.post1','Nobody');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('1O3kvRKlfEYRt98dVSJCwO',$,'Proyek Uji',$,$,$,$,(#10),#5);
#2=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#3=IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.);
#4=IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.);
#5=IFCUNITASSIGNMENT((#2,#3,#4));
#6=IFCCARTESIANPOINT((0.,0.,0.));
#7=IFCDIRECTION((0.,0.,1.));
#8=IFCDIRECTION((1.,0.,0.));
#9=IFCAXIS2PLACEMENT3D(#6,#7,#8);
#10=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#9,$);
#11=IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,#10,$,.MODEL_VIEW.,$);
#12=IFCSITE('2fOaKKJwfAyfuJV5egBwGk',$,'Site',$,$,$,$,$,$,$,$,$,$,$);
#13=IFCBUILDING('3kNnPM5tPDxxkEYbDo6fN$',$,'Gedung',$,$,$,$,$,$,$,$,$);
#14=IFCRELAGGREGATES('3BVdgIBNrCwg$F7GF5tB2n',$,$,$,#1,(#12));
#15=IFCRELAGGREGATES('3QTFrKGoTAcfq0rvvnKo2Z',$,$,$,#12,(#13));
#16=IFCBUILDINGSTOREY('35m3KsOjD8_fDzivcoxJRe',$,'Lantai 1',$,$,$,$,$,$,$);
#17=IFCBUILDINGSTOREY('04biOmVyP06OOf95VhFhD9',$,'Lantai 2',$,$,$,$,$,$,3.2);
#18=IFCRELAGGREGATES('2xheXf2gbBQOxYltX24kuP',$,$,$,#13,(#16,#17));
#19=IFCWALL('2koAYuJGr6ceISunIkrBSW',$,'Dinding A',$,$,#36,#31,$,$);
#20=IFCRELCONTAINEDINSPATIALSTRUCTURE('3SFpL1GcL4pAqqgO1K0V_2',$,$,$,(#19,#37),#16);
#21=IFCCARTESIANPOINTLIST2D(((0.,0.),(0.,200.),(6000.,200.),(6000.,0.),(0.,0.)));
#22=IFCINDEXEDPOLYCURVE(#21,$,.F.);
#23=IFCDIRECTION((0.,0.,1.));
#24=IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#22);
#25=IFCCARTESIANPOINT((0.,0.,0.));
#26=IFCDIRECTION((0.,0.,1.));
#27=IFCDIRECTION((1.,0.,0.));
#28=IFCAXIS2PLACEMENT3D(#25,#26,#27);
#29=IFCEXTRUDEDAREASOLID(#24,#28,#23,3000.);
#30=IFCSHAPEREPRESENTATION(#11,'Body','SweptSolid',(#29));
#31=IFCPRODUCTDEFINITIONSHAPE($,$,(#30));
#32=IFCCARTESIANPOINT((0.,0.,0.));
#33=IFCDIRECTION((0.,0.,1.));
#34=IFCDIRECTION((1.,0.,0.));
#35=IFCAXIS2PLACEMENT3D(#32,#33,#34);
#36=IFCLOCALPLACEMENT($,#35);
#37=IFCWALL('0J2IbJTbf638bxnUYRBt08',$,'Dinding B',$,$,#53,#48,$,$);
#38=IFCCARTESIANPOINTLIST2D(((0.,0.),(0.,200.),(4000.,200.),(4000.,0.),(0.,0.)));
#39=IFCINDEXEDPOLYCURVE(#38,$,.F.);
#40=IFCDIRECTION((0.,0.,1.));
#41=IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#39);
#42=IFCCARTESIANPOINT((0.,0.,0.));
#43=IFCDIRECTION((0.,0.,1.));
#44=IFCDIRECTION((1.,0.,0.));
#45=IFCAXIS2PLACEMENT3D(#42,#43,#44);
#46=IFCEXTRUDEDAREASOLID(#41,#45,#40,3000.);
#47=IFCSHAPEREPRESENTATION(#11,'Body','SweptSolid',(#46));
#48=IFCPRODUCTDEFINITIONSHAPE($,$,(#47));
#49=IFCCARTESIANPOINT((0.,0.,0.));
#50=IFCDIRECTION((0.,0.,1.));
#51=IFCDIRECTION((1.,0.,0.));
#52=IFCAXIS2PLACEMENT3D(#49,#50,#51);
#53=IFCLOCALPLACEMENT($,#52);
#54=IFCSLAB('0dIICp$c96tRg5CmmrnBev',$,'Pelat L2',$,$,#67,#62,$,.FLOOR.);
#55=IFCRELCONTAINEDINSPATIALSTRUCTURE('3eDI5azojAEOuXg8bK2FIh',$,$,$,(#54),#17);
#56=IFCCARTESIANPOINTLIST2D(((0.,0.),(8000.,0.),(8000.,6000.),(0.,6000.),(0.,0.)));
#57=IFCINDEXEDPOLYCURVE(#56,$,$);
#58=IFCDIRECTION((0.,0.,1.));
#59=IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#57);
#60=IFCEXTRUDEDAREASOLID(#59,$,#58,200.);
#61=IFCSHAPEREPRESENTATION(#11,'Body','SweptSolid',(#60));
#62=IFCPRODUCTDEFINITIONSHAPE($,$,(#61));
#63=IFCCARTESIANPOINT((0.,0.,3200.));
#64=IFCDIRECTION((0.,0.,1.));
#65=IFCDIRECTION((1.,0.,0.));
#66=IFCAXIS2PLACEMENT3D(#63,#64,#65);
#67=IFCLOCALPLACEMENT($,#66);
ENDSEC;
END-ISO-10303-21;
"""
